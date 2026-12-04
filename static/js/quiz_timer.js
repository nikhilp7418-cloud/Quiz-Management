document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("takeQuizForm");
  if (!form) return;

  const steps = Array.from(document.querySelectorAll(".question-step"));
  const paletteBtns = Array.from(document.querySelectorAll(".palette-btn"));
  const prevBtn = document.getElementById("prevQuestionBtn");
  const nextBtn = document.getElementById("nextQuestionBtn");
  const submitBtn = document.getElementById("submitQuizBtn");
  const timerDisplay = document.getElementById("quizTimerClock");
  const answeredCountEl = document.getElementById("answeredCountText");

  const saveUrl = form.dataset.saveUrl;
  const csrfToken = form.dataset.csrfToken;
  let remainingSeconds = parseInt(form.dataset.remainingSeconds || "0", 10);
  let currentIdx = 0;
  let isSubmitting = false;

  function updateAnsweredSummary() {
    let answered = 0;
    steps.forEach((step, idx) => {
      const checked = step.querySelector('input[type="radio"]:checked');
      const pBtn = paletteBtns[idx];
      if (checked) {
        answered += 1;
        if (pBtn) pBtn.classList.add("answered");
      } else if (pBtn) {
        pBtn.classList.remove("answered");
      }
    });
    if (answeredCountEl) {
      answeredCountEl.textContent = `${answered} of ${steps.length} answered`;
    }
  }

  function showQuestion(index) {
    if (index < 0 || index >= steps.length) return;
    currentIdx = index;

    steps.forEach((step, i) => {
      step.classList.toggle("active", i === currentIdx);
    });
    paletteBtns.forEach((btn, i) => {
      btn.classList.toggle("current", i === currentIdx);
    });

    if (prevBtn) prevBtn.disabled = currentIdx === 0;
    if (nextBtn) {
      nextBtn.style.display = currentIdx === steps.length - 1 ? "none" : "inline-flex";
    }
  }

  if (prevBtn) {
    prevBtn.addEventListener("click", () => showQuestion(currentIdx - 1));
  }
  if (nextBtn) {
    nextBtn.addEventListener("click", () => showQuestion(currentIdx + 1));
  }

  paletteBtns.forEach((btn, idx) => {
    btn.addEventListener("click", () => showQuestion(idx));
  });

  // Handle option selection + background autosave
  document.querySelectorAll(".choice-item input[type='radio']").forEach((radio) => {
    radio.addEventListener("change", () => {
      const step = radio.closest(".question-step");
      step.querySelectorAll(".choice-item").forEach((item) => item.classList.remove("selected"));
      radio.closest(".choice-item").classList.add("selected");
      updateAnsweredSummary();

      if (saveUrl) {
        fetch(saveUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": csrfToken || "",
          },
          body: JSON.stringify({
            question_id: Number(radio.dataset.questionId),
            option_id: Number(radio.value),
          }),
        }).catch(() => {
          // Form POST still submits all selected radios even if network autosave blips
        });
      }
    });
  });

  // Manual submission confirmation
  form.addEventListener("submit", (e) => {
    if (isSubmitting) return;
    const total = steps.length;
    const answered = steps.filter((s) => s.querySelector('input[type="radio"]:checked')).length;
    const msg =
      answered < total
        ? `You have answered ${answered} of ${total} questions. Are you sure you want to submit now?`
        : "Submit your completed quiz for evaluation?";
    if (!window.confirm(msg)) {
      e.preventDefault();
      return;
    }
    isSubmitting = true;
    if (submitBtn) submitBtn.disabled = true;
  });

  // Countdown timer
  function formatTime(secs) {
    const safe = Math.max(0, secs);
    const hrs = Math.floor(safe / 3600);
    const mins = Math.floor((safe % 3600) / 60);
    const s = safe % 60;
    if (hrs > 0) {
      return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    return `${String(mins).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function tickTimer() {
    if (!timerDisplay) return;
    timerDisplay.textContent = formatTime(remainingSeconds);
    if (remainingSeconds <= 60) {
      timerDisplay.classList.add("warning");
    }
    if (remainingSeconds <= 0) {
      clearInterval(timerInterval);
      if (!isSubmitting) {
        isSubmitting = true;
        if (submitBtn) submitBtn.disabled = true;
        form.submit();
      }
      return;
    }
    remainingSeconds -= 1;
  }

  updateAnsweredSummary();
  showQuestion(0);
  tickTimer();
  const timerInterval = setInterval(tickTimer, 1000);
});
