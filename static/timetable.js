let studyData = [];
let editingEntryId = null;

const form = document.getElementById("studyForm");
const message = document.getElementById("message");
const tableBody = document.getElementById("tableBody");
const submitButton = document.getElementById("submitStudyTime");
const cancelButton = document.getElementById("cancelEdit");
const startInput = document.getElementById("start");
const endInput = document.getElementById("end");
const durationInput = document.getElementById("duration");

function calculateDuration() {
    if (!startInput.value || !endInput.value) {
        durationInput.value = "";
        return null;
    }

    const toMinutes = (time) => {
        const [hours, minutes] = time.split(":").map(Number);
        return hours * 60 + minutes;
    };
    const difference = toMinutes(endInput.value) - toMinutes(startInput.value);
    if (difference <= 0) {
        durationInput.value = "";
        message.textContent = "End time must be after start time.";
        return null;
    }

    const duration = Math.round((difference / 60) * 10) / 10;
    durationInput.value = duration;
    message.textContent = "";
    return duration;
}

function cleanSubjectName(subject) {
    return subject
        .trim()
        .replace(/\s+/g, " ")
        .toLowerCase()
        .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatTime(time) {
    if (!time) return "";
    const [hours, minutes] = time.split(":").map(Number);
    const period = hours >= 12 ? "PM" : "AM";
    const displayHour = hours % 12 || 12;
    return displayHour + ":" + String(minutes).padStart(2, "0") + " " + period;
}

function renderTimetable(entries = studyData) {
    if (entries.length === 0) {
        tableBody.innerHTML = '<tr><td colspan="5">Your timetable will appear here.</td></tr>';
        return;
    }

    const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
    const sortedData = [...entries].sort((a, b) => {
        const dayDifference = days.indexOf(a.day) - days.indexOf(b.day);
        if (dayDifference !== 0) return dayDifference;
        return a.start_time.localeCompare(b.start_time);
    });
    tableBody.innerHTML = "";

    sortedData.forEach((item) => {
        const row = document.createElement("tr");
        const values = [
            item.day,
            cleanSubjectName(item.subject),
            formatTime(item.start_time) + " - " + formatTime(item.end_time),
            Number(item.duration).toFixed(1) + " hour(s)"
        ];
        values.forEach((value) => {
            const cell = document.createElement("td");
            cell.textContent = value;
            row.appendChild(cell);
        });

        const actionCell = document.createElement("td");
        const editButton = document.createElement("button");
        editButton.type = "button";
        editButton.textContent = "Edit";
        editButton.addEventListener("click", () => startEditing(item));
        actionCell.appendChild(editButton);

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.textContent = "Delete";
        deleteButton.className = "delete-entry";
        deleteButton.addEventListener("click", () => deleteEntry(item.id));
        actionCell.appendChild(deleteButton);
        row.appendChild(actionCell);
        tableBody.appendChild(row);
    });
}

async function loadTimetable() {
    const response = await fetch("/api/timetable");
    const data = await response.json();

    if (!response.ok) {
        message.textContent = data.error || "Failed to load timetable.";
        return;
    }

    studyData = data.entries || [];
    renderTimetable();
}

async function deleteEntry(entryId) {
    if (!window.confirm("Delete this timetable entry?")) return;

    const response = await fetch("/api/timetable/" + entryId, {
        method: "DELETE"
    });
    const data = await response.json();

    if (!response.ok) {
        message.textContent = data.error || "Failed to delete timetable entry.";
        return;
    }

    message.textContent = "Timetable entry deleted successfully!";
    await loadTimetable();
}

function startEditing(item) {
    editingEntryId = item.id;
    document.getElementById("day").value = item.day;
    document.getElementById("subject").value = item.subject;
    startInput.value = item.start_time;
    endInput.value = item.end_time;
    calculateDuration();
    submitButton.textContent = "Update Study Time";
    cancelButton.classList.remove("hidden");
    document.querySelector(".form-box").scrollIntoView({ behavior: "smooth" });
}

function cancelEditing() {
    editingEntryId = null;
    form.reset();
    document.getElementById("duration").value = 1;
    submitButton.textContent = "Add Study Time";
    cancelButton.classList.add("hidden");
    message.textContent = "";
}

form.addEventListener("submit", async function (event) {
    event.preventDefault();

    const day = document.getElementById("day").value;
    const subject = cleanSubjectName(document.getElementById("subject").value);
    const start = startInput.value;
    const end = endInput.value;
    const duration = calculateDuration();

    if (!subject || !day || !start || !end || !duration) {
        message.textContent = "Please fill all fields.";
        return;
    }

    if (duration === null) {
        return;
    }

    const method = editingEntryId ? "PUT" : "POST";
    const url = editingEntryId
        ? "/api/timetable/" + editingEntryId
        : "/api/timetable";
    const response = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ day, subject, start, end, duration })
    });
    const data = await response.json();

    if (!response.ok) {
        message.textContent = data.error || "Failed to save.";
        return;
    }

    const successMessage = editingEntryId
        ? "Study time updated successfully!"
        : "Study time added successfully!";
    cancelEditing();
    await loadTimetable();
    message.textContent = successMessage;
});

cancelButton.addEventListener("click", cancelEditing);
startInput.addEventListener("change", calculateDuration);
endInput.addEventListener("change", calculateDuration);

document.getElementById("generate").addEventListener("click", function () {
    if (studyData.length === 0) {
        message.textContent = "Please add study time first.";
        return;
    }
    renderTimetable(studyData);
    message.textContent = "Your weekly timetable is generated!";
});

document.addEventListener("DOMContentLoaded", loadTimetable);
