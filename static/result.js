const scoreInput = document.getElementById("score");
const resultForm = document.getElementById("resultForm");
const scoreMessage = document.getElementById("scoreMessage");
const resultBox = document.getElementById("result");
const gradeEl = document.getElementById("grade");
const scoreValue = document.getElementById("scoreValue");
const messageEl = document.getElementById("message");
const scoreProgress = document.getElementById("scoreProgress");
const progressLabel = document.getElementById("progressLabel");
const historyRows = document.getElementById("historyRows");
const historyTableWrap = document.getElementById("historyTableWrap");
const historyEmpty = document.getElementById("historyEmpty");
let quizResults = [];

resultForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const rawScore = scoreInput.value.trim();
    const numericScore = Number(rawScore);
    scoreMessage.textContent = "";
    scoreMessage.className = "inline-message";

    if (rawScore === "") {
        scoreMessage.textContent = "Please enter a score.";
        scoreMessage.className = "inline-message error";
        scoreInput.focus();
        return;
    }
    if (!Number.isFinite(numericScore) || numericScore < 0 || numericScore > 100) {
        scoreMessage.textContent = "Enter a score between 0 and 100.";
        scoreMessage.className = "inline-message error";
        scoreInput.focus();
        return;
    }

    const checkButton = document.getElementById("check");
    checkButton.disabled = true;
    checkButton.textContent = "Checking...";

    try {
        const response = await fetch("/api/result", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ score: numericScore })
        });
        const data = await response.json();

        if (!response.ok) {
            scoreMessage.textContent = data.error || "Enter a valid score.";
            scoreMessage.className = "inline-message error";
            return;
        }

        const score = Math.max(0, Math.min(100, Number(data.score)));
        resultBox.hidden = false;
        gradeEl.textContent = data.grade;
        gradeEl.className = "grade-badge";

        if (data.grade === "A+" || data.grade === "A") gradeEl.classList.add("grade-a");
        else if (data.grade === "B") gradeEl.classList.add("grade-b");
        else if (data.grade === "C" || data.grade === "D") gradeEl.classList.add("grade-cd");
        else gradeEl.classList.add("grade-f");

        scoreValue.textContent = Number.isInteger(score) ? score : score.toFixed(1);
        messageEl.textContent = data.message;
        progressLabel.textContent = score + "%";
        scoreProgress.parentElement.setAttribute("aria-valuenow", String(score));
        scoreProgress.style.width = "0%";
        requestAnimationFrame(() => {
            scoreProgress.style.width = score + "%";
        });
    } catch (error) {
        scoreMessage.textContent = "Unable to check the result. Please try again.";
        scoreMessage.className = "inline-message error";
    } finally {
        checkButton.disabled = false;
        checkButton.textContent = "Show result";
    }
});

async function loadQuizHistory() {
    try {
        const response = await fetch("/api/quiz/results");
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Failed to load quiz results.");

        quizResults = data.results || [];
        updateHistorySummary();

        historyRows.innerHTML = "";
        quizResults.forEach((item) => {
            const total = Number(item.total) || 0;
            const score = Number(item.score) || 0;
            const percentage = total > 0 ? Math.round((score / total) * 100) : 0;
            const date = item.created_at
                ? new Date(item.created_at).toLocaleDateString(undefined, {
                    year: "numeric", month: "short", day: "numeric"
                })
                : "—";

            const row = document.createElement("tr");
            row.dataset.resultId = item.id;
            row.innerHTML =
                "<td><strong>" + escapeHtml(item.subject) + "</strong></td>" +
                "<td><span class=\"difficulty-badge\">" + escapeHtml(item.difficulty) + "</span></td>" +
                "<td><strong>" + score + "/" + total + "</strong> <span>(" + percentage + "%)</span></td>" +
                "<td>" + escapeHtml(date) + "</td>" +
                "<td><button type=\"button\" class=\"delete-result-button\" data-id=\"" +
                Number(item.id) + "\">Delete</button></td>";
            historyRows.appendChild(row);
        });

        historyRows.querySelectorAll(".delete-result-button").forEach((button) => {
            button.addEventListener("click", () => deleteQuizResult(button.dataset.id));
        });
    } catch (error) {
        historyTableWrap.hidden = true;
        historyEmpty.hidden = false;
        historyEmpty.querySelector("p").textContent =
            "Quiz history could not be loaded. Try again later.";
    }
}

function updateHistorySummary() {
    if (quizResults.length === 0) {
        historyTableWrap.hidden = true;
        historyEmpty.hidden = false;
        document.getElementById("totalQuizzes").textContent = "0";
        document.getElementById("averageScore").textContent = "0%";
        document.getElementById("bestScore").textContent = "0%";
        return;
    }

    historyTableWrap.hidden = false;
    historyEmpty.hidden = true;

    const percentages = quizResults.map((item) => {
        const total = Number(item.total) || 0;
        return total > 0 ? Math.round((Number(item.score) / total) * 100) : 0;
    });
    const average = Math.round(percentages.reduce((sum, value) => sum + value, 0) / percentages.length);
    const best = Math.max(...percentages);

    document.getElementById("totalQuizzes").textContent = quizResults.length;
    document.getElementById("averageScore").textContent = average + "%";
    document.getElementById("bestScore").textContent = best + "%";
}

async function deleteQuizResult(resultId) {
    if (!window.confirm("Delete this quiz result?")) return;

    try {
        const response = await fetch("/api/quiz/results/" + resultId, {
            method: "DELETE"
        });

        if (!response.ok) {
            const data = await response.json();
            throw new Error(data.error || "Failed to delete quiz result.");
        }

        const row = historyRows.querySelector('[data-result-id="' + resultId + '"]');
        if (row) row.remove();
        quizResults = quizResults.filter((item) => String(item.id) !== String(resultId));
        updateHistorySummary();
    } catch (error) {
        window.alert(error.message || "Unable to delete the quiz result.");
    }
}

function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = String(value);
    return element.innerHTML;
}

document.addEventListener("DOMContentLoaded", loadQuizHistory);
