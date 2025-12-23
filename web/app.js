const API_BASE = "http://127.0.0.1:8000/api";

window.onerror = function (msg, url, lineNo, columnNo, error) {
    var string = msg.toLowerCase();
    var substring = "script error";
    if (string.indexOf(substring) > -1) {
        alert('Script Error: See Browser Console for Detail');
    } else {
        var message = [
            'Message: ' + msg,
            'URL: ' + url,
            'Line: ' + lineNo,
            'Column: ' + columnNo,
            'Error object: ' + JSON.stringify(error)
        ].join('\n');

        alert(message);
    }
    return false;
};

let tasks = [];
let periodsConfig = [];

window.onload = async () => {
    // Rely on DOMContentLoaded for server config loading
};

window.toggleEndRepeat = function () {
    const repeat = document.getElementById('new-task-repeat').value;
    const container = document.getElementById('end-repeat-container');
    if (repeat !== 'None') {
        container.classList.remove('hidden');
    } else {
        container.classList.add('hidden');
    }
}

// --- Init ---
document.addEventListener('DOMContentLoaded', async () => {
    // Initialize New Task Deadline to Today
    const today = new Date().toISOString().split('T')[0];
    const taskDeadlineInput = document.getElementById('new-task-deadline');
    if (taskDeadlineInput) taskDeadlineInput.value = today;

    // Show Current Week
    updateCurrentWeekDisplay();

    // Setup Drag and Drop
    setupDragAndDrop();

    await loadPeriods();
    await loadServerConfig();
    await loadPersistentTasks();
});

function setupDragAndDrop() {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('schedule-file');

    if (dropZone && fileInput) {
        // Prevent default drag behaviors
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
            dropZone.addEventListener(eventName, preventDefaults, false);
            document.body.addEventListener(eventName, preventDefaults, false);
        });

        // Highlight drop area when item is dragged over it
        ['dragenter', 'dragover'].forEach(eventName => {
            dropZone.addEventListener(eventName, highlight, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dropZone.addEventListener(eventName, unhighlight, false);
        });

        // Handle dropped files
        dropZone.addEventListener('drop', handleDrop, false);

        // Handle click to upload
        dropZone.addEventListener('click', () => fileInput.click());

        // Handle file selection via dialog
        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFiles(e.target.files);
            }
        });
    }
}

async function loadPersistentTasks() {
    try {
        const res = await fetch(`${API_BASE}/persistent_tasks`);
        tasks = await res.json();
        renderTasks();
        console.log("DEBUG: Persistent tasks loaded:", tasks);
    } catch (e) {
        console.error("Failed to load persistent tasks:", e);
    }
}

async function syncPersistentTasks() {
    try {
        await fetch(`${API_BASE}/persistent_tasks`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(tasks)
        });
    } catch (e) {
        console.error("Failed to sync tasks:", e);
    }
}

async function loadPeriods() {
    try {
        const res = await fetch(`${API_BASE}/periods`);
        periodsConfig = await res.json();
        renderPeriodsTable();
    } catch (e) {
        console.error("Failed to load periods:", e);
    }
}
window.loadPeriods = loadPeriods;

function renderPeriodsTable() {
    const body = document.getElementById('periods-config-body');
    if (!body) return;
    body.innerHTML = '';
    periodsConfig.forEach((p, index) => {
        const tr = document.createElement('tr');
        tr.style.borderBottom = "1px solid rgba(255,255,255,0.05)";
        tr.innerHTML = `
            <td style="padding: 8px;"><input type="text" value="${p.name}" class="period-name-input" data-index="${index}" style="background:transparent; border:none; color:white; width: 100%;"></td>
            <td style="padding: 8px;"><input type="text" value="${p.time}" class="period-time-input" data-index="${index}" style="background:transparent; border:none; color:white; width: 100%;"></td>
            <td style="padding: 8px; text-align: center;"><span class="delete-btn" onclick="removePeriod(${index})">✕</span></td>
        `;
        body.appendChild(tr);
    });
}

async function savePeriods() {
    const nameInputs = document.querySelectorAll('.period-name-input');
    const timeInputs = document.querySelectorAll('.period-time-input');
    const newConfig = [];
    nameInputs.forEach((input, i) => {
        newConfig.push({
            name: input.value,
            time: timeInputs[i].value
        });
    });

    try {
        const res = await fetch(`${API_BASE}/periods`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(newConfig)
        });
        if (res.ok) {
            periodsConfig = newConfig;
            if (window.currentTimeline) {
                renderCalendarTable(window.currentTimeline);
            }
            alert("时间设置已保存！已同步至最终规划表。");
        }
    } catch (e) {
        alert("保存失败: " + e.message);
    }
}
window.savePeriods = savePeriods;

window.addPeriod = function () {
    // Read current values first to not lose pending changes
    updatePeriodsConfigFromUI();
    periodsConfig.push({ name: `第${periodsConfig.length + 1}节`, time: "00:00-00:00" });
    renderPeriodsTable();
}

window.removePeriod = function (index) {
    updatePeriodsConfigFromUI();
    periodsConfig.splice(index, 1);
    renderPeriodsTable();
}

function updatePeriodsConfigFromUI() {
    const nameInputs = document.querySelectorAll('.period-name-input');
    const timeInputs = document.querySelectorAll('.period-time-input');
    const newConfig = [];
    nameInputs.forEach((input, i) => {
        newConfig.push({
            name: input.value,
            time: timeInputs[i].value
        });
    });
    periodsConfig = newConfig;
}


function updateCurrentWeekDisplay() {
    const input = document.getElementById('semester-start-date');
    if (!input) return null;
    const semesterStart = input.value;
    if (!semesterStart) return null;

    const start = new Date(semesterStart);
    const today = new Date();
    start.setHours(0, 0, 0, 0);
    today.setHours(0, 0, 0, 0);

    const day = start.getDay() || 7;
    const startMonday = new Date(start);
    startMonday.setDate(start.getDate() - day + 1);

    const diffTime = today - startMonday;
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
    let currentWeek = Math.floor(diffDays / 7) + 1;
    if (currentWeek < 1) currentWeek = 1;

    const headerP = document.querySelector('#tasks header p');
    if (headerP) {
        headerP.innerHTML = `添加本周任务。当前系统时间第 <strong style="color:var(--accent-color)">${currentWeek}</strong> 周`;
    }
    return currentWeek;
}

// --- Tab Navigation ---
window.showTab = function (tabId) {
    // Hide all tab contents
    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.classList.remove('active');
    });

    // Show target tab
    document.getElementById(tabId).classList.add('active');

    // Update sidebar active state
    document.querySelectorAll('.nav-links li').forEach(li => {
        li.classList.remove('active');
        // Simple heuristic: check if onclick contains the tabId
        if (li.getAttribute('onclick') && li.getAttribute('onclick').includes(tabId)) {
            li.classList.add('active');
        }
    });
}

function preventDefaults(e) {
    e.preventDefault();
    e.stopPropagation();
}

function highlight(e) {
    document.getElementById('drop-zone').classList.add('highlight');
}

function unhighlight(e) {
    document.getElementById('drop-zone').classList.remove('highlight');
}

function handleDrop(e) {
    const dt = e.dataTransfer;
    const files = dt.files;
    handleFiles(files);
}

function handleFiles(files) {
    if (files.length > 0) {
        const file = files[0];
        // Validate image
        if (!file.type.startsWith('image/')) {
            alert('请上传图片文件');
            return;
        }

        // Update input file (for form submission logic compatibility if needed, 
        // though we use FormData anyway). 
        // Note: You can't programmatically set file input value easily for security, 
        // so we store it in a variable or just use the dropped file directly.
        // For simplicity, let's just preview and store it globally or usage.
        window.currentScheduleFile = file;

        previewFile(file);
    }
}

function previewFile(file) {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onloadend = function () {
        const img = document.getElementById('img-preview');
        img.src = reader.result;
        img.classList.remove('hidden');
    }
}

// Global for upload logic
window.currentScheduleFile = null;

// --- Config ---
async function saveConfig() {
    const parserUrl = document.getElementById('gem-parser-url').value;
    const schedulerUrl = document.getElementById('gem-scheduler-url').value;
    const semesterStart = document.getElementById('semester-start-date').value;

    if (semesterStart) localStorage.setItem('semester-start-date', semesterStart);

    await fetch(`${API_BASE}/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            parser_url: parserUrl,
            scheduler_url: schedulerUrl,
            semester_start_date: semesterStart
        })
    });
    updateCurrentWeekDisplay();
    alert('配置已保存！');
}

// In app.js, find the existing init block and improve loadConfig 
async function loadServerConfig() {
    try {
        const res = await fetch(`${API_BASE}/config`);
        const data = await res.json();
        if (data.parser_url) document.getElementById('gem-parser-url').value = data.parser_url;
        if (data.scheduler_url) document.getElementById('gem-scheduler-url').value = data.scheduler_url;
        if (data.semester_start_date) {
            console.log("DEBUG: Setting semester_start_date from server:", data.semester_start_date);
            document.getElementById('semester-start-date').value = data.semester_start_date;
            localStorage.setItem('semester-start-date', data.semester_start_date);
        } else {
            console.warn("DEBUG: No semester_start_date returned from server.");
        }

        if (data.has_schedule) {
            console.log("Schedule found, switching to tasks tab.");
            showTab('tasks');
        }

        // Try to auto-load plan for current week
        const currentWeek = updateCurrentWeekDisplay();
        if (currentWeek) {
            console.log("DEBUG: Attempting to auto-load plan for week", currentWeek);
            try {
                const planRes = await fetch(`${API_BASE}/load_plan?week=${currentWeek}`);
                if (planRes.ok) {
                    const planData = await planRes.json();
                    window.currentTimeline = planData.timeline;
                    renderCalendarTable(planData.timeline);
                    showTab('result');
                    console.log("DEBUG: Auto-loaded plan for week", currentWeek);
                }
            } catch (e) {
                console.log("DEBUG: No auto-load plan found for current week.");
            }
        }
    } catch (e) {
        console.error("Failed to load server config:", e);
    }
}

window.testConnection = async function () {
    try {
        const res = await fetch(`${API_BASE}/ping`);
        const data = await res.json();
        alert(`连接成功！\n服务器时间: ${data.time}\nAPI 地址: ${API_BASE}`);
    } catch (e) {
        alert(`连接失败！请确认后端已运行。\n错误信息: ${e}\nAPI 地址: ${API_BASE}`);
    }
}

// --- Upload ---
async function uploadAndParse() {
    // Use the file from drop or input
    let file = window.currentScheduleFile;

    // Fallback if user used dialog but didn't drop (handled by change listener updating window.currentScheduleFile)

    if (!file) {
        // Try getting from input directly if window var unset
        const fileInput = document.getElementById('schedule-file');
        if (fileInput.files.length > 0) file = fileInput.files[0];
    }

    if (!file) return alert("请先选择图片文件");

    const statusBox = document.getElementById('parse-status');
    const statusMsg = document.getElementById('parse-msg');
    const loader = statusBox.querySelector('.loader');
    const preview = document.getElementById('schedule-preview');

    statusBox.classList.remove('hidden');
    loader.classList.remove('hidden');
    statusMsg.innerText = "正在上传并解析 (Gemini Parser)...";
    preview.classList.add('hidden');

    const formData = new FormData();
    formData.append('file', file);

    try {
        const res = await fetch(`${API_BASE}/upload_schedule`, {
            method: 'POST',
            body: formData
        });

        if (!res.ok) throw new Error("解析失败");

        const data = await res.json();

        statusMsg.innerText = "解析成功！正在跳转至任务录入...";
        preview.innerText = JSON.stringify(data, null, 2);
        preview.classList.remove('hidden');

        // Auto hide status and navigate
        setTimeout(() => {
            statusBox.classList.add('hidden');
            showTab('tasks');
        }, 2000);

    } catch (e) {
        statusMsg.innerText = "解析失败: " + e.message;
    } finally {
        loader.classList.add('hidden');
    }
}

// --- Tasks ---
function addTask() {
    const nameInput = document.getElementById('new-task-name');
    const durInput = document.getElementById('new-task-duration');
    const deadInput = document.getElementById('new-task-deadline');
    const repeatInput = document.getElementById('new-task-repeat');
    const endRepeatInput = document.getElementById('new-task-end-repeat');

    const name = nameInput.value.trim();
    if (!name) return;

    tasks.push({
        name: name,
        duration: durInput.value.trim(),
        deadline: deadInput.value.trim(),
        repeat: repeatInput.value,
        end_repeat: endRepeatInput.value.trim()
    });
    renderTasks();
    syncPersistentTasks();

    nameInput.value = '';
    durInput.value = '';
    repeatInput.value = 'None';
    endRepeatInput.value = '';
    window.toggleEndRepeat();

    const today = new Date().toISOString().split('T')[0];
    deadInput.value = today;
}

function renderTasks() {
    const list = document.getElementById('task-list');
    list.innerHTML = '';

    tasks.forEach((t, index) => {
        const li = document.createElement('li');
        li.className = 'task-item';
        let repeatInfo = t.repeat !== 'None' ? ` | ${t.repeat === 'Daily' ? '每天' : '每周'} (至 ${t.end_repeat || '结束'})` : '';
        li.innerHTML = `
            <div>
                <span>${t.name}</span>
                <span class="meta">${t.duration || '自动估时'} | ${t.deadline || '无截止'}${repeatInfo}</span>
            </div>
            <span class="delete-btn" onclick="removeTask(${index})">✕</span>
        `;
        list.appendChild(li);
    });
}

function removeTask(index) {
    tasks.splice(index, 1);
    renderTasks();
    syncPersistentTasks();
}

// --- Generate ---
async function generatePlan() {
    console.log("DEBUG: generatePlan clicked. Tasks:", tasks);
    if (tasks.length === 0) return alert("请至少添加一个任务");

    showTab('result');
    const container = document.getElementById('timeline-container');

    // Get latest config values locally to send with request

    // Get latest config values locally to send with request
    const semesterStart = document.getElementById('semester-start-date').value;
    console.log("DEBUG: Semester Start Date from UI:", semesterStart);

    if (!semesterStart) {
        if (!confirm("您尚未设置‘学期开始日期’，程序将默认当前为‘第 1 周’。这可能导致无法正确匹配您的课程表（大部课程从第 4 周开始）。是否继续？")) {
            showTab('setup');
            return;
        }
    }

    let referenceDateStr = new Date().toISOString().split('T')[0];
    let targetWeek = 1;
    if (semesterStart) {
        // Calculate week different
        const start = new Date(semesterStart);
        const plan = new Date(referenceDateStr);
        // Normalize to start of day (midnight)
        start.setHours(0, 0, 0, 0);
        plan.setHours(0, 0, 0, 0);

        // Find Monday of start week
        const day = start.getDay() || 7; // 1 (Mon) - 7 (Sun)
        const startMonday = new Date(start);
        startMonday.setDate(start.getDate() - day + 1);

        const diffTime = plan - startMonday;
        const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
        // 0-6 days = Week 1. 7-13 days = Week 2.
        targetWeek = Math.floor(diffDays / 7) + 1;

        if (targetWeek < 1) targetWeek = 1; // Basic safety
        console.log(`DEBUG: Calculated Week ${targetWeek} for date ${referenceDateStr}`);
    } else {
        console.warn("DEBUG: No semester start date provided, defaulting to Week 1");
    }

    const payload = {
        tasks: tasks,
        semester_start_date: semesterStart,
        target_week: targetWeek
    };
    console.log("DEBUG: Sending payload to /api/generate_plan:", payload);

    try {
        const res = await fetch(`${API_BASE}/generate_plan`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        console.log("DEBUG: Fetch response status:", res.status);

        const data = await res.json(); // Expected { timeline: [...] }
        window.currentTimeline = data.timeline;

        renderCalendarTable(data.timeline);

    } catch (e) {
        console.error("Plan generation failed:", e);
        alert("生成规划失败: " + e.message);
    }
}

function renderCalendarTable(timeline) {
    const body = document.getElementById('calendar-body');
    const placeholder = document.getElementById('calendar-placeholder');
    body.innerHTML = '';
    placeholder.classList.add('hidden');

    if (!timeline || timeline.length === 0) {
        placeholder.innerText = "未生成任何规划。";
        placeholder.classList.remove('hidden');
        return;
    }

    const periods = (periodsConfig && periodsConfig.length > 0) ? periodsConfig : [
        { name: "第1节", time: "08:00-08:45" },
        { name: "第2节", time: "08:55-09:40" },
        { name: "第3节", time: "10:00-10:45" },
        { name: "第4节", time: "10:55-11:40" },
        { name: "第5节", time: "13:00-13:45" },
        { name: "第6节", time: "13:55-14:40" },
        { name: "第7节", time: "15:00-15:45" },
        { name: "第8节", time: "15:55-16:40" },
        { name: "第9节", time: "18:00-18:45" },
        { name: "第10节", time: "18:55-19:40" },
        { name: "第11节", time: "20:00-20:45" },
        { name: "第12节", time: "20:55-21:40" },
        { name: "晚间", time: "21:40-23:00" }
    ];

    // Tracker for rowspan usage: skipCells[pIndex][day]
    const skipCells = Array.from({ length: periods.length }, () => Array(8).fill(false));

    periods.forEach((p, pIndex) => {
        const tr = document.createElement('tr');

        // Time label cell
        const timeHeaderTd = document.createElement('td');
        timeHeaderTd.innerHTML = `<strong>${p.name}</strong><br><small>${p.time}</small>`;
        tr.appendChild(timeHeaderTd);

        for (let day = 1; day <= 7; day++) {
            if (skipCells[pIndex][day]) continue; // Cell belongs to a rowspan from above

            const td = document.createElement('td');
            const cell = document.createElement('div');
            cell.className = 'calendar-cell';

            const slotStart = p.time.split('-')[0];
            const slotEnd = p.time.split('-')[1];

            // Find overlapping item
            const eventItem = timeline.find(item => {
                if (item.day_of_week !== day) return false;
                const itemStart = item.start_time;
                const itemEnd = item.end_time || item.start_time;
                return itemStart < slotEnd && itemEnd > slotStart;
            });

            if (eventItem) {
                // Determine how many adjacent slots this item covers
                let spanCount = 1;
                for (let i = pIndex + 1; i < periods.length; i++) {
                    const nextP = periods[i];
                    const ns = nextP.time.split('-')[0];
                    const ne = nextP.time.split('-')[1];

                    const is = eventItem.start_time;
                    const ie = eventItem.end_time || eventItem.start_time;

                    if (is < ne && ie > ns) {
                        spanCount++;
                        skipCells[i][day] = true;
                    } else {
                        break; // Stop if no longer overlapping
                    }
                }

                if (spanCount > 1) {
                    td.rowSpan = spanCount;
                }

                const event = document.createElement('div');
                event.className = `event-card type-${eventItem.type}`;
                event.style.height = '100%';
                event.style.display = 'flex';
                event.style.flexDirection = 'column';
                event.style.justifyContent = 'center';
                event.title = `${eventItem.name}\n${eventItem.start_time} - ${eventItem.end_time}\n${eventItem.description || ''}`;
                event.innerText = eventItem.name;
                cell.appendChild(event);
            }

            td.appendChild(cell);
            tr.appendChild(td);
        }
        body.appendChild(tr);
    });
}

async function downloadScheduleJSON() {
    if (!window.currentTimeline) return alert("请先生成规划");

    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    const filename = `schedule_${timestamp}.json`;
    const dataContent = JSON.stringify({ timeline: window.currentTimeline }, null, 2);

    try {
        const res = await fetch(`${API_BASE}/save_export`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                filename: filename,
                content: dataContent,
                type: 'json'
            })
        });
        const result = await res.json();
        if (res.ok) {
            alert(`JSON 已成功保存至服务器本地:\ndata/exports/${filename}`);
        } else {
            throw new Error(result.detail || "保存失败");
        }
    } catch (e) {
        alert("保存 JSON 失败: " + e.message);
    }
}

async function saveScheduleAsImage() {
    const calendar = document.getElementById('calendar-view');
    if (!calendar) return;

    try {
        // High quality scale
        const canvas = await html2canvas(calendar, {
            backgroundColor: '#0f172a',
            scale: 2
        });
        const imageData = canvas.toDataURL('image/png');
        const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
        const filename = `my_schedule_${timestamp}.png`;

        const res = await fetch(`${API_BASE}/save_export`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                filename: filename,
                content: imageData,
                type: 'image'
            })
        });
        const result = await res.json();
        if (res.ok) {
            alert(`图片已成功保存至服务器本地:\ndata/exports/${filename}`);
        } else {
            throw new Error(result.detail || "保存失败");
        }
    } catch (e) {
        alert("保存图片失败: " + e.message);
    }
}
