import os
import time
import json
import logging
import asyncio
import re
from playwright.async_api import async_playwright, TimeoutError

# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# Console Handler
ch = logging.StreamHandler()
ch.setFormatter(formatter)
logger.addHandler(ch)

# File Handler for debugging
log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'agent_log.txt')
print(f"DEBUG: Setting up FileHandler for {log_path}", flush=True)
try:
    fh = logging.FileHandler(log_path, mode='a', encoding='utf-8')
    fh.setFormatter(formatter)
    logger.addHandler(fh)
    logger.info(f"Agent logger initialized. Logging to: {log_path}")
except Exception as e:
    print(f"DEBUG: Failed to setup FileHandler: {e}", flush=True)

class GeminiAgent:
    def __init__(self, user_data_dir="user_data", headless=False):
        print(f"DEBUG: GeminiAgent.__init__ called with user_data_dir={user_data_dir}", flush=True)
        self.user_data_dir = os.path.abspath(user_data_dir)
        self.headless = headless
        self.playwright = None
        self.browser_context = None
        self.page = None
        self.is_ready = False
        self._lock = asyncio.Lock()

    async def start(self, force=False):
        """Starts the Playwright browser with persistent context."""
        print(f"DEBUG: GeminiAgent.start entered. force={force}", flush=True)
        async with self._lock:
            logger.info(f"Start called. is_ready={self.is_ready}, headless={self.headless}, force={force}")
            
            if force:
                logger.info("Force restart requested. Closing existing browser...")
                await self.close()

            if self.is_ready and self.browser_context:
                try:
                    # Test connection by creating a temporary page
                    test_page = await self.browser_context.new_page()
                    await test_page.close()
                    logger.info("Browser context is active.")
                    if not self.page or self.page.is_closed():
                        self.page = self.browser_context.pages[0] if self.browser_context.pages else await self.browser_context.new_page()
                    return
                except Exception as e:
                    logger.info(f"Browser context check failed: {e}. Resetting agent.")
                    self.is_ready = False
                    self.browser_context = None

        if not self.playwright:
            logger.info("Initializing Playwright...")
            self.playwright = await async_playwright().start()
        
        # Clean up possible lock files if on Windows
        lock_files = [
            os.path.join(self.user_data_dir, "SingletonLock"),
            os.path.join(self.user_data_dir, "lockfile"),
            os.path.join(self.user_data_dir, "Default", "Web Data Lock"),
            os.path.join(self.user_data_dir, "Default", "History Lock")
        ]
        for lock in lock_files:
            try:
                if os.path.exists(lock):
                    logger.info(f"Removing lock file: {lock}")
                    os.remove(lock)
            except:
                pass

        # Use Chromium based browser (Chrome/Edge)
        try:
            logger.info(f"Attempting to launch Chrome context in {self.user_data_dir}...")
            # We add a timeout to launch itself so we don't hang forever
            self.browser_context = await asyncio.wait_for(
                self.playwright.chromium.launch_persistent_context(
                    user_data_dir=self.user_data_dir,
                    headless=self.headless,
                    channel="chrome", 
                    no_viewport=True,
                    args=[
                        "--start-maximized", 
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--window-position=0,0",
                        "--force-device-scale-factor=1",
                        "--no-first-run",
                        "--disable-gpu",
                        "--disable-dev-shm-usage"
                    ],
                    viewport=None,
                    accept_downloads=True
                ), 
                timeout=30
            )
            logger.info("Chrome context launched successfully.")
        except Exception as e:
            logger.info(f"Could not launch 'chrome', trying 'msedge'. Error: {e}")
            try:
                self.browser_context = await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=self.user_data_dir,
                    headless=self.headless,
                    channel="msedge",
                    args=["--start-maximized", "--disable-gpu"],
                    viewport=None
                )
                logger.info("Edge context launched successfully.")
            except Exception as e3:
                logger.warning(f"Could not launch 'msedge', trying default chromium. Error: {e3}")
                try:
                    self.browser_context = await self.playwright.chromium.launch_persistent_context(
                        user_data_dir=self.user_data_dir,
                        headless=self.headless,
                        args=["--start-maximized", "--disable-gpu"],
                        viewport=None
                    )
                    logger.info("Default Chromium context launched successfully.")
                except Exception as e2:
                    logger.error(f"FATAL: All browser launch attempts failed. {e2}")
                    self.is_ready = False
                    raise

        if len(self.browser_context.pages) > 0:
            self.page = self.browser_context.pages[0]
        else:
            self.page = await self.browser_context.new_page()
            
        self.is_ready = True
        logger.info("Agent is ready.")

    async def _ensure_page(self, url=None):
        print(f"DEBUG: GeminiAgent._ensure_page entered for URL: {url}", flush=True)
        logger.info(f"Ensuring page for URL: {url}")
        if not self.is_ready or not self.page:
            await self.start()
        
        # Double check if page is actually valid
        try:
            is_closed = self.page.is_closed()
            if is_closed:
                raise Exception("Page is closed")
        except Exception as e:
            logger.info(f"Page check failed: {e}. Restarting browser.")
            await self.start(force=True)

        if url:
            try:
                # Always bring to front first to ensure visibility if we are navigating
                logger.info("Bringing page to front.")
                await self.page.bring_to_front()

                if self.page.url != url:
                    logger.info(f"Navigating to {url}")
                    await self.page.goto(url, timeout=45000) # Increased timeout
                    try:
                        await self.page.wait_for_load_state("networkidle", timeout=10000)
                    except:
                        pass
                
                # Check for "Gem deleted" or generic errors that might need a refresh or restart
                # expanded for Chinese UI
                page_content = await self.page.content()
                error_keywords = ["Gem deleted", "Gem 已被删除", "无法访问", "未能找到此 Gem"]
                if any(kw in page_content for kw in error_keywords):
                    logger.warning(f"Detected potential error state for Gem at {url}.")
                    # If it's explicitly deleted, don't just restart, tell the user.
                    if "Gem deleted" in page_content or "Gem 已被删除" in page_content:
                         raise Exception(f"Gem 已失效 (Deleted): {url}. 请在设置中更新为有效的 Gem URL。")
                    
                    logger.info("Attempting fresh start for non-fatal error...")
                    await self.start(force=True)
                    await self.page.goto(url, timeout=45000)
                    await self.page.bring_to_front()

            except Exception as e:
                logger.info(f"Navigation or Visibility error: {e}. Attempting fresh restart...")
                try:
                    # Final attempt: full close and full restart
                    await self.start(force=True)
                    await self.page.goto(url, timeout=60000)
                    await self.page.bring_to_front()
                except Exception as final_e:
                    logger.error(f"FATAL: Failed to reach Gem URL even after restart: {final_e}")
                    raise Exception(f"Failed to open Gemini page: {final_e}")

    async def upload_image_and_prompt(self, gem_url, image_path, prompt_text):
        """
        Uploads an image using file chooser interception and sends a prompt.
        """
        await self._ensure_page(gem_url)
        
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        try:
            logger.info(f"Attempting to upload: {image_path}")
            
            # Potential selectors for the 'Plus' / 'Add' / 'Upload' button
            add_btn_selectors = [
                "button[aria-label*='Add']", 
                "button[aria-label*='Upload']", 
                "button[aria-label*='Insert']",
                "button[aria-label*='上传']",
                "button[aria-label*='添加']",
                ".upload-card-button", 
                "button.mat-mdc-tooltip-trigger" 
            ]
            
            # 1. Find the button
            add_btn = None
            for selector in add_btn_selectors:
                try:
                    elem = await self.page.query_selector(selector)
                    if elem and await elem.is_visible():
                        add_btn = elem
                        logger.info(f"Found initial add button: {selector}")
                        break
                except:
                    continue
            
            if not add_btn:
                logger.warning("No add button found. Waiting for generic selector...")
                add_btn = await self.page.wait_for_selector(".upload-card-button, button[aria-label*='上传']", timeout=5000)

            # Click the add button.
            await add_btn.click()
            await asyncio.sleep(1) # Wait for animation/menu

            # 2. Check if a menu request "Upload" appeared.
            upload_item_selectors = [
                "button[aria-label*='Upload image']",
                "button[aria-label*='上传图片']",
                "button[aria-label*='Upload file']",
                "button[aria-label*='上传文件']",
                "button:has-text('Upload file')",
                "button:has-text('上传文件')",
                "div[role='menuitem']:has-text('Upload')",
                "div[role='menuitem']:has-text('上传')",
                "span:has-text('Upload image')",
                "span:has-text('上传图片')"
            ]
            
            upload_item = None
            for sel in upload_item_selectors:
                try:
                    item = await self.page.query_selector(sel)
                    if item and await item.is_visible():
                        upload_item = item
                        logger.info(f"Found data-upload menu item: {sel}")
                        break
                except:
                    continue

            # 3. Intercept File Chooser
            trigger_element = upload_item if upload_item else add_btn
            
            if upload_item:
                 logger.info("Clicking specific upload menu item with chooser expectation.")
                 async with self.page.expect_file_chooser(timeout=10000) as fc_info:
                    await upload_item.click()
            else:
                 # Checking if maybe the direct click worked or if we need to click "input[type=file]" if it appeared?
                 logger.warning("No sub-menu item found. Trying to find file input directly or re-clicking add button with chooser...")
                 
                 file_input = await self.page.query_selector("input[type='file']")
                 if file_input:
                     logger.info("Found input[type='file'] appeared.")
                     await file_input.set_input_files(image_path)
                     # Skip the fc_info part
                 else:
                     logger.error("Could not find upload item or file input.")
                     await self.page.screenshot(path="debug_upload_menu_fail.png")
                     raise Exception("Upload menu opened but option not found.")

            if 'fc_info' in locals() and trigger_element == upload_item:
                file_chooser = await fc_info.value
                await file_chooser.set_files(image_path)
                logger.info("File set in chooser via menu item.")

            # 3b. Wait for upload to complete
            logger.info("Waiting for thumbnail...")
            await asyncio.sleep(3) 
            
            # 4. Send Prompt
            await self._send_prompt_text_only(prompt_text)
            
            return await self.get_latest_response()

        except Exception as e:
            logger.error(f"Error in upload: {e}")
            try:
                await self.page.screenshot(path="debug_upload_error.png")
            except:
                pass
            raise

    async def send_text_prompt(self, gem_url, prompt_text):
        await self._ensure_page(gem_url)
        return await self._send_prompt_text_only(prompt_text, wait_response=True)

    async def _send_prompt_text_only(self, text, wait_response=False):
        """Internal helper to Type and Enter."""
        logger.info("Sending prompt text...")
        
        # Selectors for the main chat input
        input_selectors = [
            "div[contenteditable='true']", 
            "textarea", 
            "div[role='textbox']",
            "rich-textarea"
        ]
        
        textbox = None
        for sel in input_selectors:
            try:
                textbox = await self.page.wait_for_selector(sel, timeout=2000)
                if textbox:
                    break
            except:
                continue
                
        if not textbox:
            raise Exception("Could not find chat input box.")
            
        await textbox.fill(text)
        await asyncio.sleep(0.5)
        await textbox.press("Enter")
        
        if wait_response:
            return await self.get_latest_response()

    async def get_latest_response(self, min_stable_sec=2, timeout=60):
        """
        Robust streaming response capture.
        """
        logger.info("Waiting for Gemini response...")
        
        start_time = time.time()
        
        # --- Stage 1: Wait for a new response bubble to appear ---
        # We assume the user just sent a message, so we look for the last response bubble.
        # But simply looking for the last one might find the OLD one if the new one hasn't appeared yet.
        # Ideally, we should have counted them before sending.
        # However, relying on the 'Stop' button appearing is a good proxy that a new response started.
        
        # Wait for "Stop" button to potentially appear (indicating generation started) OR 
        # for a new model-response element to appear at the bottom.
        
        target_element = None
        
        # Let's wait up to 10s for generation to START (Stop button visible or new response)
        wait_start = time.time()
        while time.time() - wait_start < 10:
            stop_btn = await self.page.query_selector("button[aria-label*='Stop'], button[aria-label*='停止']")
            if stop_btn and await stop_btn.is_visible():
                break
            await asyncio.sleep(0.5)
            
        # Now we track the LAST response element
        # Wait for at least one response element
        try:
             await self.page.wait_for_selector("model-response, .model-response-text", timeout=5000)
        except:
             pass

        # --- Stage 2: Stream Stability Detection ---
        last_text = ""
        stable_counter = 0
        stream_start = time.time()
        
        while time.time() - stream_start < timeout:
            try:
                # Re-query the list of responses to get the very last one
                responses = await self.page.query_selector_all("model-response")
                if not responses:
                    responses = await self.page.query_selector_all(".model-response-text")
                
                if not responses:
                    # Check if we were redirected to an error page mid-stream
                    page_content = await self.page.content()
                    if "Gem 已被删除" in page_content or "Gem deleted" in page_content:
                        raise Exception("Gem 在生成响应期间失效。")
                    
                    await asyncio.sleep(1)
                    continue
                    
                target_element = responses[-1]
                current_text = await target_element.inner_text()
                current_text = current_text.strip()
            except Exception as e:
                if "destroyed" in str(e) or "navigation" in str(e).lower():
                    logger.warning(f"Polling interrupted by navigation/destruction: {e}. Checking status...")
                    await asyncio.sleep(2)
                    # Check if it was a redirect to an error
                    content = await self.page.content()
                    if "Gem 已被删除" in content or "Gem deleted" in content:
                        raise Exception("Gem 已失效或被删除。")
                    continue
                raise

            # Logic A: Fast finish detection
            if "[end of output]" in current_text.lower():
                logger.info("Detected [end of output] marker.")
                clean_text = re.sub(r'\[end of output\]', '', current_text, flags=re.IGNORECASE).strip()
                return self._extract_json(clean_text)

            # Logic B: UI State + Text Stability
            stop_btn = await self.page.query_selector("button[aria-label*='Stop'], button[aria-label*='停止']")
            is_generating_ui = False
            if stop_btn and await stop_btn.is_visible():
                is_generating_ui = True
            
            if current_text == last_text:
                if len(current_text) > 0:
                    stable_counter += 1
            else:
                stable_counter = 0
                last_text = current_text
            
            # If UI says stopped (or never started) AND text is stable
            if not is_generating_ui and stable_counter >= 4:
                # Filter out "Thinking..." or empty states if possible
                if len(current_text) > 5 and "思考中" not in current_text:
                     logger.info("Response stabilized.")
                     return self._extract_json(current_text)
            
            await asyncio.sleep(0.5)

        logger.warning("Timeout waiting for stable response.")
        if target_element:
            return self._extract_json(await target_element.inner_text())
        return None

    def _extract_json(self, text):
        if not text:
            return None
            
        # 1. Try Markdown Code Block
        matches = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
        if matches:
            try:
                return json.loads(matches[-1])
            except:
                pass
        
        # 2. Try raw JSON extraction (first { to last })
        try:
            start_idx = text.find('{')
            end_idx = text.rfind('}')
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_str = text[start_idx : end_idx + 1]
                return json.loads(json_str)
        except:
            pass
            
        logger.error("Failed to extract valid JSON from response.")
        logger.debug(f"Raw text was: {text[:200]}...") # Log start of text
        return None

    async def close(self):
        if self.browser_context:
            await self.browser_context.close()
        if self.playwright:
            await self.playwright.stop()

if __name__ == "__main__":
    async def main():
        agent = GeminiAgent(headless=False)
        await agent.start()
        print("Agent started. Closing in 5s...")
        await asyncio.sleep(5)
        await agent.close()
        
    asyncio.run(main())
