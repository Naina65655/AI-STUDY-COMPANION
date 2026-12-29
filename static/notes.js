const notesInput = document.getElementById("notesInput");
const summarizeBtn = document.getElementById("summarizeBtn");
const clearBtn = document.getElementById("clearBtn");
const summaryOutput = document.getElementById("summaryOutput");
const keyPoints = document.getElementById("keyPoints");
const copyBtn = document.getElementById("copyBtn");
const notesMessage = document.getElementById("notesMessage");

function escapeHtml(text) {
  const element = document.createElement("div");
  element.textContent = text;
  return element.innerHTML;
}

function renderMarkdown(markdown) {
  const source = String(markdown || "");

  if (window.marked && window.DOMPurify) {
    marked.setOptions({
      gfm: true,
      breaks: true
    });
    const html = marked.parse(source);
    return DOMPurify.sanitize(html, {
      USE_PROFILES: { html: true }
    });
  }

  // Safe fallback if a CDN is unavailable.
  return source
    .split(/\n+/)
    .map(function (line) {
      const trimmed = line.trim();
      if (!trimmed) return "";
      if (/^#{1,6}\s/.test(trimmed)) {
        const headingText = trimmed.replace(/^#{1,6}\s*/, "");
        return "<p><strong>" + escapeHtml(headingText) + "</strong></p>";
      }
      if (/^[-*]\s/.test(trimmed)) {
        return "<div>• " + escapeHtml(trimmed.replace(/^[-*]\s*/, "")) + "</div>";
      }
      return "<p>" + escapeHtml(trimmed) + "</p>";
    })
    .join("");
}

function getKeyPointLines(markdown) {
  const lines = String(markdown || "")
    .split(/\n+/)
    .map(function (line) {
      return line
        .replace(/^#{1,6}\s*/, "")
        .replace(/^[-*]\s*/, "")
        .replace(/^\d+[.)]\s*/, "")
        .replace(/[*_`]/g, "")
        .replace(/\s+/g, " ")
        .trim();
    })
    .filter(Boolean);

  if (lines.length > 0) {
    return lines.slice(0, 5);
  }

  return String(markdown || "")
    .split(/[.!?]+/)
    .map(function (sentence) { return sentence.trim(); })
    .filter(Boolean)
    .slice(0, 5);
}

summarizeBtn.addEventListener("click", async function () {
  const notes = notesInput.value.trim();

  if (notes === "") {
    notesMessage.textContent = "Please enter your notes first!";
    notesMessage.className = "message error";
    return;
  }
  summarizeBtn.disabled = true;
  summarizeBtn.classList.add("loading");
  summarizeBtn.textContent = "Summarizing";
  notesMessage.textContent = "";

  try {
    const response = await fetch("/summarize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Failed to summarize notes.");

    summaryOutput.innerHTML = renderMarkdown(data.summary);
    keyPoints.innerHTML = "";
    getKeyPointLines(data.summary).forEach(function (point) {
      const li = document.createElement("li");
      li.textContent = point;
      keyPoints.appendChild(li);
    });
    notesMessage.textContent = "Summary generated successfully.";
    notesMessage.className = "message success";
  } catch (error) {
    notesMessage.textContent = error.message;
    notesMessage.className = "message error";
  } finally {
    summarizeBtn.disabled = false;
    summarizeBtn.classList.remove("loading");
    summarizeBtn.textContent = "Summarize My Notes";
  }
});

// Clear everything
clearBtn.addEventListener("click", function () {
  notesInput.value = "";
  summaryOutput.textContent = "Your summary will appear here.";
  keyPoints.innerHTML =
    "<li>Your important points will appear here.</li>";
  notesMessage.textContent = "Notes cleared.";
  notesMessage.className = "message";
});

// Copy summary
copyBtn.addEventListener("click", async function () {
  const summary = summaryOutput.textContent;

  if (
    !summary ||
    summary === "Your summary will appear here."
  ) {
    notesMessage.textContent = "There is no summary to copy!";
    notesMessage.className = "message error";
    return;
  }

  try {
    await navigator.clipboard.writeText(summary);
    notesMessage.textContent = "Summary copied successfully!";
    notesMessage.className = "message success";
  } catch (error) {
    notesMessage.textContent = "Could not copy. Please select and copy the summary manually.";
    notesMessage.className = "message error";
  }
});