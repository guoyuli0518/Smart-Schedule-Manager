import os
import json
import shutil
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response
from pydantic import BaseModel

from browser_agent import GeminiAgent

# --- Configuration ---
CONFIG_FILE = "data/config.json"
DEFAULT_USER_DATA_DIR = "user_data"

def load_initial_config():
    """Loads initial configuration from file or returns defaults."""
    config = {
        "parser_url": "",
        "scheduler_url": "",
        "semester_start_date": None,
        "user_data_dir": DEFAULT_USER_DATA_DIR
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved_config = json.load(f)
                config.update(saved_config)
        except Exception as e:
            print(f"Error loading config: {e}")
    return config

# Initialize from config
_initial_config = load_initial_config()
SCHEDULE_PARSER_GEM_URL = _initial_config["parser_url"]
TASK_SCHEDULER_GEM_URL = _initial_config["scheduler_url"]
USER_DATA_DIR = os.path.abspath(_initial_config.get("user_data_dir", DEFAULT_USER_DATA_DIR))
PROMPTS_DIR = "prompts"

# Default Periods Configuration
PERIODS_CONFIG = [
    {"name": "第1节", "time": "08:00-08:45"},
    {"name": "第2节", "time": "08:55-09:40"},
    {"name": "第3节", "time": "10:00-10:45"},
    {"name": "第4节", "time": "10:55-11:40"},
    {"name": "第5节", "time": "13:00-13:45"},
    {"name": "第6节", "time": "13:55-14:40"},
    {"name": "第7节", "time": "15:00-15:45"},
    {"name": "第8节", "time": "15:55-16:40"},
    {"name": "第9节", "time": "18:00-18:45"},
    {"name": "第10节", "time": "18:55-19:40"},
    {"name": "第11节", "time": "20:00-20:45"},
    {"name": "第12节", "time": "20:55-21:40"},
    {"name": "晚间", "time": "21:40-23:00"}
]

# --- Models ---
class TaskItem(BaseModel):
    name: str
    duration: Optional[str] = None
    deadline: Optional[str] = None
    repeat: Optional[str] = "None" # "None", "Daily", "Weekly"
    end_repeat: Optional[str] = None # "YYYY-MM-DD"

class TaskList(BaseModel):
    tasks: List[TaskItem]
    semester_start_date: Optional[str] = None # "YYYY-MM-DD"
    target_week: Optional[int] = 1

class ConfigUpdate(BaseModel):
    parser_url: str
    scheduler_url: str
    semester_start_date: Optional[str] = None

# --- App Setup ---
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the 'web' directory at /web
app.mount("/web", StaticFiles(directory="web"), name="web")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Backend")

# Global Agent Instance
agent = None

# Configure logging to file
log_file_path = os.path.join(os.getcwd(), "backend_debug.log")
fh = logging.FileHandler(log_file_path, mode='a', encoding='utf-8')
fh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
logger.addHandler(fh)
logger.info(f"Backend logger initialized. Logging to: {log_file_path}")

def get_agent():
    print("DEBUG: backend_api.get_agent() called", flush=True)
    global agent
    if agent is None:
        print("DEBUG: Initializing new GeminiAgent instance", flush=True)
        logger.info("Initializing GeminiAgent...")
        agent = GeminiAgent(user_data_dir=USER_DATA_DIR, headless=False)
    else:
        print("DEBUG: Using existing GeminiAgent instance", flush=True)
        logger.info("Using existing GeminiAgent instance.")
    return agent

# --- Routes ---

@app.on_event("startup")
def startup_event():
    # Ensure directories exist
    os.makedirs("data", exist_ok=True)
    os.makedirs("data/exports", exist_ok=True)
    os.makedirs("data/plans", exist_ok=True)

class SaveExport(BaseModel):
    filename: str
    content: str  # JSON string or Base64 image data
    type: str     # "json" or "image"

@app.post("/api/save_export")
async def save_export(data: SaveExport):
    try:
        export_dir = "data/exports"
        file_path = os.path.join(export_dir, data.filename)
        
        if data.type == "image":
            # Strip base64 prefix if present
            if "," in data.content:
                header, encoded = data.content.split(",", 1)
            else:
                encoded = data.content
            
            import base64
            with open(file_path, "wb") as f:
                f.write(base64.b64decode(encoded))
        else:
            # JSON or text
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(data.content)
        
        logger.info(f"Export saved: {file_path}")
        return {"status": "saved", "path": file_path}
    except Exception as e:
        logger.error(f"Save export failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get('/favicon.ico', include_in_schema=False)
async def favicon():
    return Response(status_code=204)

@app.get("/api/ping")
def ping():
    return {"status": "ok", "time": str(datetime.now())}


@app.post("/api/config")
def update_config(config: ConfigUpdate):
    global SCHEDULE_PARSER_GEM_URL, TASK_SCHEDULER_GEM_URL
    SCHEDULE_PARSER_GEM_URL = config.parser_url
    TASK_SCHEDULER_GEM_URL = config.scheduler_url
    
    # Persist to file
    config_to_save = config.dict()
    config_to_save["user_data_dir"] = USER_DATA_DIR # Preserve user_data_dir if not in model
    
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config_to_save, f, ensure_ascii=False, indent=2)
        
    return {"status": "updated"}

def get_smart_semester_start():
    now = datetime.now()
    year = now.year
    month = now.month
    day = now.day

    # Logic: Fall (Sep 1 - Jan 24), Spring (Mar 1 - Jul 11)
    target_date = None
    
    # Check Fall semester
    # Case A: Sep - Dec of current year
    if month >= 9:
        target_date = datetime(year, 9, 1)
    # Case B: Jan 1 - Jan 24 of next calendar year (still Fall semester)
    elif month == 1 and day <= 24:
        target_date = datetime(year - 1, 9, 1)
    # Check Spring semester
    elif 3 <= month <= 7:
        if month == 7 and day > 11:
            pass # Summer holiday
        else:
            target_date = datetime(year, 3, 2)
    
    if target_date:
        # Find the Monday of that week
        monday = target_date - timedelta(days=target_date.weekday())
        return monday.strftime("%Y-%m-%d")
    
    return None

@app.get("/api/config")
def get_config():
    data = {
        "parser_url": SCHEDULE_PARSER_GEM_URL,
        "scheduler_url": TASK_SCHEDULER_GEM_URL,
        "semester_start_date": None,
        "has_schedule": os.path.exists("data/schedule.json")
    }
    # Load physical config if exists
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
            data.update(saved_data)
    
    # If still no date, use smart default
    if not data.get("semester_start_date"):
        data["semester_start_date"] = get_smart_semester_start()
        
    return data

@app.get("/api/periods")
def get_periods():
    # Load from file if exists, otherwise return default
    if os.path.exists("data/periods.json"):
        with open("data/periods.json", "r", encoding="utf-8") as f:
            return json.load(f)
    return PERIODS_CONFIG

@app.post("/api/periods")
def update_periods(periods: List[dict]):
    global PERIODS_CONFIG
    PERIODS_CONFIG = periods
    with open("data/periods.json", "w", encoding="utf-8") as f:
        json.dump(periods, f, ensure_ascii=False, indent=2)
    return {"status": "updated"}

@app.get("/api/persistent_tasks")
def get_persistent_tasks():
    path = "data/persistent_tasks.json"
    tasks = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            tasks = json.load(f)
    
    # Auto-cleanup expired tasks
    today_str = datetime.now().strftime("%Y-%m-%d")
    filtered_tasks = []
    cleaned_any = False
    
    for t in tasks:
        deadline = t.get("deadline")
        # If no deadline, keep it. If deadline exists, check if expired.
        if not deadline or deadline >= today_str:
            filtered_tasks.append(t)
        else:
            cleaned_any = True
            print(f"DEBUG: Cleaning up expired task: {t.get('name')} (Deadline: {deadline})", flush=True)

    if cleaned_any:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(filtered_tasks, f, ensure_ascii=False, indent=2)
            
    return filtered_tasks

@app.post("/api/persistent_tasks")
def update_persistent_tasks(tasks: List[dict]):
    with open("data/persistent_tasks.json", "w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)
    return {"status": "saved"}

@app.get("/api/load_plan")
def load_plan(week: int):
    path = f"data/plans/plan_week_{week}.json"
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="No plan found for this week")

@app.post("/api/upload_schedule")
async def upload_schedule(file: UploadFile = File(...)):
    """
    1. Save uploaded image to data/
    2. Read parser prompt
    3. Call Agent to upload image + prompt
    4. Return Parsed JSON
    """
    try:
        file_path = f"data/{file.filename}"
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Read prompt
        with open(f"{PROMPTS_DIR}/schedule_parser_prompt.txt", "r", encoding="utf-8") as f:
            prompt_text = f.read()

        agent_instance = get_agent()
        # Await the async method
        response_json = await agent_instance.upload_image_and_prompt(
            SCHEDULE_PARSER_GEM_URL, 
            os.path.abspath(file_path), 
            prompt_text
        )
        
        if not response_json:
            raise HTTPException(status_code=500, detail="Failed to get valid JSON from Gemini.")

        # Save result locally
        with open("data/schedule.json", "w", encoding="utf-8") as f:
            json.dump(response_json, f, ensure_ascii=False, indent=2)

        return response_json

    except Exception as e:
        logger.error(f"Upload failed: {e}")
        # Log stack trace if possible
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/generate_plan")
async def generate_plan(task_list: TaskList):
    """
    1. Save tasks to data/tasks.json
    2. Read schedule.json
    3. Calculate Target Week Date Range based on Semester Start
    4. Construct Prompt
    5. Call Agent
    """
    print("\n" + "="*50, flush=True)
    print("CRITICAL: generate_plan endpoint reached!", flush=True)
    print("="*50 + "\n", flush=True)
    try:
        print(f"DEBUG: generate_plan called with {len(task_list.tasks)} tasks.", flush=True)
        # Save tasks
        # ... (rest of function)
        with open("data/tasks.json", "w", encoding="utf-8") as f:
            json.dump(task_list.dict(), f, ensure_ascii=False, indent=2)
            
        # Read Schedule
        if not os.path.exists("data/schedule.json"):
            raise HTTPException(status_code=400, detail="Schedule not found. Please upload schedule first.")
            
        with open("data/schedule.json", "r", encoding="utf-8") as f:
            full_schedule = json.load(f)
            
        # Filter classes by target week
        filtered_classes = []
        target_week = task_list.target_week or 1
        total_classes = len(full_schedule.get("classes", []))
        
        for cls in full_schedule.get("classes", []):
            start_w = cls.get("start_week", 1)  # Default to week 1 if missing
            end_w = cls.get("end_week", 20)      # Default to week 20 if missing
            if start_w <= target_week <= end_w:
                filtered_classes.append(cls)
        
        print(f"DEBUG: Found {len(filtered_classes)} classes for week {target_week} (out of {total_classes} total).", flush=True)
        if total_classes > 0 and len(filtered_classes) == 0:
            print(f"WARNING: All {total_classes} classes were filtered out for week {target_week}!", flush=True)
            # Add a hint to the prompt later if empty
            schedule_note = f" (NOTE: No classes found for Week {target_week} in the provided schedule. This is expected if the semester has not started yet.)"
        else:
            schedule_note = ""
            
        schedule_data = filtered_classes # Just the list
            
        # ... date context ...
        date_context = ""
        # ... (skipping context code for brevity, will keep it in actual file)
        if task_list.semester_start_date and task_list.target_week:
            try:
                start_date = datetime.strptime(task_list.semester_start_date, "%Y-%m-%d")
                week1_start = start_date - timedelta(days=start_date.weekday()) 
                target_week_start = week1_start + timedelta(weeks=(task_list.target_week - 1))
                target_week_end = target_week_start + timedelta(days=6)
                
                date_context = (
                    f"\n**IMPORTANT DATE CONTEXT:**\n"
                    f"Validation: You are planning for **Week {task_list.target_week}**.\n"
                    f"The Monday of Week {task_list.target_week} is {target_week_start.strftime('%Y-%m-%d')}.\n"
                    f"The Sunday of Week {task_list.target_week} is {target_week_end.strftime('%Y-%m-%d')}.\n"
                    f"Please map 'Day 1' (Monday) to {target_week_start.strftime('%Y-%m-%d')} in your final output."
                )
            except Exception as e:
                logger.warning(f"Date calculation failed: {e}")

        # Get effective periods config
        effective_periods = get_periods()
        periods_str = "\n".join([f"- {p['name']}: {p['time']}" for p in effective_periods])
        
        # Current status context
        now = datetime.now()
        current_time_str = now.strftime("%Y-%m-%d %H:%M (周%w)").replace("周0", "周日").replace("周1", "周一").replace("周2", "周二").replace("周3", "周三").replace("周4", "周四").replace("周5", "周五").replace("周6", "周六")
        
        status_context = (
            f"\n**CURRENT STATUS:**\n"
            f"Current System Time: {current_time_str}\n"
            f"IMPORTANT: For TODAY ({now.strftime('%Y-%m-%d')}), you MUST only schedule extra tasks (type: 'task') AFTER the current system time ({now.strftime('%H:%M')}). Previous slots are already occupied or passed.\n"
        )

        # Read Prompt Template
        with open(f"{PROMPTS_DIR}/task_scheduler_prompt.txt", "r", encoding="utf-8") as f:
            base_prompt = f.read()
            
        # Construct Final Prompt
        final_prompt = base_prompt.replace("{{target_week}}", str(task_list.target_week or 1))
        final_prompt = final_prompt.replace("{{periods_config}}", periods_str)
        final_prompt = final_prompt.replace("{{current_time_context}}", status_context)
        final_prompt += f"\n\n{date_context}\n\n"
        final_prompt += f"**FIXED SCHEDULE JSON (List of classes for THIS WEEK){schedule_note}:**\n```json\n{json.dumps(filtered_classes, ensure_ascii=False)}\n```\n\n"
        final_prompt += f"**TASKS LIST JSON (Activities to plan):**\n```json\n{json.dumps(task_list.dict(), ensure_ascii=False)}\n```"
        
        print("\n" + "#"*40)
        print("DEBUG: PROMPT SENT TO GEMINI:")
        print(final_prompt)
        print("#"*40 + "\n")
        logger.info(f"Final prompt prepared. Length: {len(final_prompt)}")
        logger.info(f"Target URL: {TASK_SCHEDULER_GEM_URL}")
        
        agent_instance = get_agent()
        logger.info("Calling agent.send_text_prompt (awaiting)...")
        
        # Await the async method
        response_json = await agent_instance.send_text_prompt(
            TASK_SCHEDULER_GEM_URL,
            final_prompt
        )
        logger.info("Agent returned successfully.")
        
        if not response_json:
            raise HTTPException(status_code=500, detail="Failed to get valid plan from Gemini.")
            
        # Save plan for auto-loading
        plan_path = f"data/plans/plan_week_{target_week}.json"
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(response_json, f, ensure_ascii=False, indent=2)
            
        return response_json

    except Exception as e:
        logger.error(f"Generate Plan failed: {e}")
        import traceback
        traceback.print_exc()
        # Provide a more user-friendly message if it's a browser error
        error_msg = str(e)
        if "Gem 已失效" in error_msg or "被删除" in error_msg:
            # Let the specific message through
            pass
        elif "Failed to open Gemini page" in error_msg:
            error_msg = f"无法打开 Gemini 页面，请检查网络连接或 Gem URL 是否正确。具体错误: {error_msg}"
        elif "Could not find chat input box" in error_msg:
            error_msg = "无法找到对话框，可能是页面加载太慢或页面结构发生了变化。"
        
        raise HTTPException(status_code=500, detail=error_msg)
