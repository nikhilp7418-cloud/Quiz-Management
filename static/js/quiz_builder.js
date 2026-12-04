document.addEventListener("DOMContentLoaded", () => {
  const container = document.getElementById("questionsContainer");
  const addBtn = document.getElementById("addQuestionBtn");
  const form = document.getElementById("quizBuilderForm");
  const jsonInput = document.getElementById("questionsJsonInput");

  if (!container || !addBtn || !form || !jsonInput) return;

  let questions = [];
  try {
    questions = JSON.parse(jsonInput.value || "[]");
  } catch {
    questions = [];
  }

  if (!Array.isArray(questions) || questions.length === 0) {
    questions = [createEmptyQuestion()];
  }

  function createEmptyQuestion() {
    return {
      id: null,
      question_text: "",
      marks: 1,
      correct_index: 0,
      options: [
        { id: null, option_text: "" },
        { id: null, option_text: "" },
        { id: null, option_text: "" },
        { id: null, option_text: "" },
      ],
    };
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function syncFromDom() {
    const cards = container.querySelectorAll(".question-builder-card");
    const updated = [];
    cards.forEach((card, idx) => {
      const qIdRaw = card.dataset.questionId;
      const qId = qIdRaw ? Number(qIdRaw) : null;
      const qText = card.querySelector(".q-text-input").value;
      const marksVal = parseInt(card.querySelector(".q-marks-input").value, 10) || 1;
      const checkedRadio = card.querySelector(`input[name="correct_radio_${idx}"]:checked`);
      const correctIdx = checkedRadio ? parseInt(checkedRadio.value, 10) : 0;

      const opts = [];
      card.querySelectorAll(".opt-text-input").forEach((optInput) => {
        const oIdRaw = optInput.dataset.optionId;
        opts.push({
          id: oIdRaw ? Number(oIdRaw) : null,
          option_text: optInput.value,
        });
      });

      updated.push({
        id: qId,
        question_text: qText,
        marks: marksVal,
        correct_index: correctIdx,
        options: opts,
      });
    });
    questions = updated;
    jsonInput.value = JSON.stringify(questions);
  }

  function render() {
    container.innerHTML = "";
    const optionLetters = ["A", "B", "C", "D"];

    questions.forEach((q, idx) => {
      const card = document.createElement("div");
      card.className = "question-builder-card";
      if (q.id) card.dataset.questionId = String(q.id);

      const optsHtml = [0, 1, 2, 3]
        .map((optIdx) => {
          const opt = (q.options && q.options[optIdx]) || { id: null, option_text: "" };
          const isCorrect = Number(q.correct_index) === optIdx;
          return `
            <div class="option-input-row ${isCorrect ? "is-correct" : ""}">
              <input
                type="radio"
                name="correct_radio_${idx}"
                value="${optIdx}"
                ${isCorrect ? "checked" : ""}
                title="Mark Option ${optionLetters[optIdx]} as correct"
                aria-label="Mark Option ${optionLetters[optIdx]} as correct"
              />
              <span style="font-weight:700; color:#64748b; font-size:13px;">${optionLetters[optIdx]}.</span>
              <input
                type="text"
                class="opt-text-input"
                data-option-id="${opt.id || ""}"
                value="${escapeHtml(opt.option_text)}"
                placeholder="Option ${optionLetters[optIdx]}"
                required
              />
            </div>
          `;
        })
        .join("");

      card.innerHTML = `
        <div class="question-builder-head">
          <div style="display:flex; align-items:center; gap:10px;">
            <span class="badge badge-purple">Question ${idx + 1}</span>
            <label style="font-size:12.5px; color:#475569; display:flex; align-items:center; gap:6px;">
              Marks:
              <input
                type="number"
                class="form-control q-marks-input"
                value="${q.marks || 1}"
                min="1"
                max="100"
                style="width:74px; padding:4px 8px;"
                required
              />
            </label>
          </div>
          <button
            type="button"
            class="btn btn-outline-danger btn-sm remove-question-btn"
            ${questions.length === 1 ? "disabled" : ""}
          >
            Remove
          </button>
        </div>

        <div class="form-group">
          <label class="form-label">Question Text *</label>
          <textarea
            class="form-control q-text-input"
            rows="2"
            placeholder="Enter your multiple-choice question..."
            required
          >${escapeHtml(q.question_text)}</textarea>
        </div>

        <div class="form-group" style="margin-bottom:0;">
          <label class="form-label">Answer Options * <span style="font-weight:400; color:#64748b;">(select the radio button next to the correct answer)</span></label>
          <div class="options-grid-2">
            ${optsHtml}
          </div>
        </div>
      `;

      // Highlight selected correct option row immediately
      card.querySelectorAll(`input[name="correct_radio_${idx}"]`).forEach((radio) => {
        radio.addEventListener("change", () => {
          card.querySelectorAll(".option-input-row").forEach((r) => r.classList.remove("is-correct"));
          radio.closest(".option-input-row").classList.add("is-correct");
        });
      });

      const removeBtn = card.querySelector(".remove-question-btn");
      removeBtn.addEventListener("click", () => {
        if (questions.length <= 1) return;
        syncFromDom();
        questions.splice(idx, 1);
        render();
      });

      container.appendChild(card);
    });

    jsonInput.value = JSON.stringify(questions);
  }

  addBtn.addEventListener("click", () => {
    syncFromDom();
    questions.push(createEmptyQuestion());
    render();
  });

  form.addEventListener("submit", (e) => {
    syncFromDom();
    const title = (form.querySelector('input[name="title"]').value || "").trim();
    const desc = (form.querySelector('textarea[name="description"]').value || "").trim();
    const dur = parseInt(form.querySelector('input[name="duration_minutes"]').value, 10);

    if (title.length < 3 || desc.length < 5 || !dur || dur < 1) {
      e.preventDefault();
      alert("Please fill out a valid quiz title, description, and duration (1-180 minutes).");
      return;
    }

    for (let i = 0; i < questions.length; i++) {
      const q = questions[i];
      if (!q.question_text.trim()) {
        e.preventDefault();
        alert(`Question ${i + 1}: Please enter the question text.`);
        return;
      }
      if (q.options.some((o) => !o.option_text.trim())) {
        e.preventDefault();
        alert(`Question ${i + 1}: Please fill in all 4 answer options.`);
        return;
      }
    }
  });

  render();
});
