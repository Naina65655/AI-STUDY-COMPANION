document.addEventListener("DOMContentLoaded", async function () {
    const studyHours = document.getElementById("studyHours");
    const deadlineCount = document.getElementById("deadlineCount");
    const quizCount = document.getElementById("quizCount");
    const subjectCount = document.getElementById("subjectCount");
    const activityList = document.getElementById("activityList");
    const deadlineList = document.getElementById("deadlineList");

    try {
        const response = await fetch("/api/dashboard/stats");
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Failed to load dashboard data.");
        }

        studyHours.textContent =
            Number(data.total_study_hours || 0).toFixed(1) + " hrs";
        deadlineCount.textContent = data.upcoming_deadlines_count || 0;
        quizCount.textContent = data.quizzes_count || 0;
        subjectCount.textContent = data.subjects_count || 0;

        activityList.innerHTML = "";
        if (!data.recent_activity || data.recent_activity.length === 0) {
            const empty = document.createElement("p");
            empty.textContent = "No recent activity yet.";
            activityList.appendChild(empty);
        } else {
            data.recent_activity.forEach((activity) => {
                const item = document.createElement("li");
                item.className = "activity-item";
                item.textContent = activity;
                activityList.appendChild(item);
            });
        }

        deadlineList.innerHTML = "";
        if (!data.upcoming_deadlines || data.upcoming_deadlines.length === 0) {
            const empty = document.createElement("p");
            empty.textContent = "No upcoming deadlines.";
            deadlineList.appendChild(empty);
        } else {
            data.upcoming_deadlines.forEach((deadline) => {
                const item = document.createElement("li");
                item.className = "deadline-item";

                const subject = document.createElement("strong");
                subject.textContent = deadline.subject_name;

                const date = document.createElement("small");
                date.textContent = deadline.deadline;

                item.appendChild(subject);
                item.appendChild(date);
                deadlineList.appendChild(item);
            });
        }
    } catch (error) {
        studyHours.textContent = "0.0 hrs";
        deadlineCount.textContent = "0";
        quizCount.textContent = "0";
        subjectCount.textContent = "0";
        activityList.textContent = "No recent activity yet.";
        deadlineList.textContent = "No upcoming deadlines.";
        console.error(error);
    }

    document.querySelectorAll(".stat-card[data-href]").forEach((card) => {
        card.setAttribute("role", "link");
        card.setAttribute("tabindex", "0");
        const navigate = () => {
            window.location.href = card.dataset.href;
        };
        card.addEventListener("click", navigate);
        card.addEventListener("keydown", (event) => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                navigate();
            }
        });
    });

    const today = document.getElementById("today");
    if (today) {
        today.textContent = new Date().toLocaleDateString(undefined, {
            weekday: "short",
            month: "short",
            day: "numeric"
        });
    }

    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");
    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", function () {
            sidebar.classList.toggle("open");
        });
    }
});
