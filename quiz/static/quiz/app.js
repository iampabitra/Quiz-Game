(() => {
  const initialDataEl = document.getElementById("initial-quiz-data");
  const initial = initialDataEl ? JSON.parse(initialDataEl.textContent) : {};

  const state = {
    player: initial.player || {},
    categories: initial.categories || [],
    avatars: initial.avatars || ["🦊", "🐼", "🦁", "🐸", "🦄", "🤖"],
    leaderboard: initial.leaderboard || { top_runs: [], top_players: [] },
    difficulty: "easy",
    questionCount: 15,
    mixMode: false,
    selectedCategories: ["code"],
    soundOn: true,
    activeQuiz: null,
    currentQIndex: 0,
    correctCount: 0,
    timerId: null,
    autoNextId: null,
    secondsLeft: 60,
    timeLimit: 60,
    answeredCurrent: false,
    finishing: false,
  };

  const FUNNY_TIPS = [
    "💡 Pro tip: Read fast, trust your gut, and blame typos on your keyboard!",
    "🧠 Scientific fact: Picking 'C' blindly only works 25% of the time. Choose wisely!",
    "⚡ Beat half the timer to unlock 5 shiny Speed Stars!",
    "🍕 Every quiz completed levels you up—no grinding side-quests required!",
    "👀 No peeking at another tab... our quiz owl is watching!",
  ];

  // CSRF helper for Django POST requests
  function getCookie(name) {
    const match = document.cookie.match(new RegExp(`(^|; )${name}=([^;]+)`));
    return match ? decodeURIComponent(match[2]) : "";
  }

  async function apiFetch(url, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if ((options.method || "GET").toUpperCase() !== "GET") {
      headers["X-CSRFToken"] = getCookie("csrftoken");
    }
    const resp = await fetch(url, { ...options, headers });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || "Request failed");
    }
    return data;
  }

  // Lightweight Web Audio API sound effects (zero external assets needed)
  let audioCtx = null;
  function playTone(type) {
    if (!state.soundOn) return;
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const now = audioCtx.currentTime;
      const playNote = (freq, start, dur, wave = "sine", gainVal = 0.08) => {
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = wave;
        osc.frequency.setValueAtTime(freq, start);
        gain.gain.setValueAtTime(gainVal, start);
        gain.gain.exponentialRampToValueAtTime(0.001, start + dur);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start(start);
        osc.stop(start + dur);
      };
      if (type === "good") {
        playNote(523.25, now, 0.12, "triangle", 0.09);
        playNote(659.25, now + 0.08, 0.16, "triangle", 0.09);
      } else if (type === "bad") {
        playNote(240, now, 0.14, "sawtooth", 0.05);
        playNote(180, now + 0.1, 0.18, "sawtooth", 0.05);
      } else if (type === "win") {
        [523.25, 659.25, 783.99, 1046.5].forEach((f, idx) =>
          playNote(f, now + idx * 0.09, 0.24, "triangle", 0.09)
        );
      }
    } catch {
      // Ignore if audio context is blocked before gesture
    }
  }

  function formatSeconds(sec) {
    const s = Math.max(0, Math.floor(sec));
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return `${mins}:${String(rem).padStart(2, "0")}`;
  }

  function renderStarsText(rating) {
    const full = Math.floor(rating);
    const half = rating - full >= 0.5 ? 1 : 0;
    const empty = Math.max(0, 5 - full - half);
    return "★".repeat(full) + (half ? "⯪" : "") + "☆".repeat(empty);
  }

  // DOM References
  const views = {
    lobby: document.getElementById("view-lobby"),
    arena: document.getElementById("view-arena"),
    leaderboard: document.getElementById("view-leaderboard"),
    custom: document.getElementById("view-custom"),
  };

  function switchView(target) {
    Object.entries(views).forEach(([key, el]) => {
      const active = key === target;
      el.hidden = !active;
      el.classList.toggle("is-active", active);
    });
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.nav === target);
    });
    if (target === "leaderboard") {
      loadLeaderboard();
    }
  }

  // Render Player Stats
  function renderPlayer() {
    const p = state.player;
    document.getElementById("header-avatar").textContent = p.avatar || "🦊";
    document.getElementById("header-name").textContent = p.display_name || "Quiz Explorer";
    document.getElementById("header-level-pill").textContent = `Lv. ${p.level || 1} • ${p.xp || 0} XP`;

    document.getElementById("hero-avatar").textContent = p.avatar || "🦊";
    document.getElementById("hero-level-title").textContent = p.level_title || "Curious Sprout 🌱";
    document.getElementById("hero-level-num").textContent = p.level || 1;
    document.getElementById("hero-xp").textContent = p.xp || 0;
    document.getElementById("hero-quizzes").textContent = p.total_quizzes || 0;
    document.getElementById("hero-acc").textContent = `${p.accuracy_percent || 0}%`;
  }

  // Render Categories Grid & Filter Dropdown
  function renderCategories() {
    const grid = document.getElementById("category-grid");
    const filterSelect = document.getElementById("lb-filter-cat");
    const prevFilter = filterSelect.value || "all";

    grid.innerHTML = "";
    filterSelect.innerHTML = `<option value="all">All Categories</option>
      <option value="all-mix">Mega All-Topics Mix</option>
      <option value="custom-mix">Custom Multi-Mix</option>`;

    state.categories.forEach((cat) => {
      const selected = state.selectedCategories.includes(cat.slug);
      const totalQ = (cat.counts?.easy || 0) + (cat.counts?.hard || 0) + (cat.counts?.difficult || 0);
      const diffCount = cat.counts?.[state.difficulty] || 0;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `cat-card${selected ? " is-selected" : ""}`;
      btn.style.setProperty("--cat-accent", cat.accent_color || "#6366f1");
      btn.dataset.slug = cat.slug;
      btn.innerHTML = `
        <div class="cat-top-row">
          <span class="cat-emoji">${cat.emoji}</span>
          <span class="cat-badge">${selected ? "✓ Selected" : cat.is_custom ? "✨ Custom" : `${diffCount || totalQ} Qs`}</span>
        </div>
        <h3 class="cat-name">${escapeHtml(cat.name)}</h3>
        <p class="cat-tagline">${escapeHtml(cat.tagline)}</p>
      `;
      btn.addEventListener("click", () => handleCategoryClick(cat.slug));
      grid.appendChild(btn);

      const opt = document.createElement("option");
      opt.value = cat.slug;
      opt.textContent = `${cat.emoji} ${cat.name}`;
      filterSelect.appendChild(opt);
    });

    if ([...filterSelect.options].some((o) => o.value === prevFilter)) {
      filterSelect.value = prevFilter;
    }
    updateLaunchSummary();
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function handleCategoryClick(slug) {
    if (state.mixMode) {
      if (state.selectedCategories.includes(slug)) {
        if (state.selectedCategories.length > 1) {
          state.selectedCategories = state.selectedCategories.filter((s) => s !== slug);
        }
      } else {
        state.selectedCategories = [...state.selectedCategories.filter((s) => s !== "all"), slug];
      }
    } else {
      state.selectedCategories = [slug];
    }
    renderCategories();
  }

  function updateLaunchSummary() {
    const timeLimit = Math.round((state.questionCount / 30) * 120);
    document.getElementById("question-count-label").textContent = state.questionCount;
    document.getElementById("timer-preview-pill").textContent = `⏱️ ${formatSeconds(timeLimit)} limit`;

    let catDesc = "Quiz";
    if (state.selectedCategories.includes("all")) {
      catDesc = "🌈 Mega All-Topics Mix";
    } else if (state.selectedCategories.length > 1) {
      catDesc = `🎲 Custom Mix (${state.selectedCategories.length} topics)`;
    } else {
      const cat = state.categories.find((c) => c.slug === state.selectedCategories[0]);
      catDesc = cat ? `${cat.emoji} ${cat.name}` : "Quiz";
    }

    const diffLabel = state.difficulty.charAt(0).toUpperCase() + state.difficulty.slice(1);
    document.getElementById("launch-summary-text").textContent =
      `${catDesc} • ${diffLabel} • ${state.questionCount} Questions (${formatSeconds(timeLimit)})`;
  }

  // Difficulty selection
  document.querySelectorAll(".mode-card").forEach((card) => {
    card.addEventListener("click", () => {
      state.difficulty = card.dataset.difficulty;
      document.querySelectorAll(".mode-card").forEach((c) => {
        const active = c === card;
        c.classList.toggle("is-selected", active);
        c.setAttribute("aria-checked", active ? "true" : "false");
      });
      renderCategories();
    });
  });

  // Question count slider & presets
  const rangeEl = document.getElementById("question-count-range");
  function setQuestionCount(val) {
    const clamped = Math.max(15, Math.min(30, Number(val) || 15));
    state.questionCount = clamped;
    rangeEl.value = clamped;
    document.querySelectorAll(".quick-count-row .chip-btn").forEach((btn) => {
      btn.classList.toggle("is-active", Number(btn.dataset.count) === clamped);
    });
    updateLaunchSummary();
  }

  rangeEl.addEventListener("input", (e) => setQuestionCount(e.target.value));
  document.querySelectorAll(".quick-count-row .chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => setQuestionCount(btn.dataset.count));
  });

  // Mix mode toggles
  const mixBtn = document.getElementById("toggle-mix-mode-btn");
  mixBtn.addEventListener("click", () => {
    state.mixMode = !state.mixMode;
    mixBtn.classList.toggle("is-active", state.mixMode);
    mixBtn.setAttribute("aria-pressed", state.mixMode ? "true" : "false");
    mixBtn.textContent = `🎲 Custom Multi-Mix: ${state.mixMode ? "ON" : "OFF"}`;
    if (!state.mixMode && state.selectedCategories.length > 1) {
      state.selectedCategories = [state.selectedCategories[0]];
    }
    if (state.selectedCategories.includes("all")) {
      state.selectedCategories = [state.categories[0]?.slug || "code"];
    }
    renderCategories();
  });

  document.getElementById("select-all-mix-btn").addEventListener("click", () => {
    state.selectedCategories = ["all"];
    state.mixMode = false;
    mixBtn.classList.remove("is-active");
    mixBtn.setAttribute("aria-pressed", "false");
    mixBtn.textContent = "🎲 Custom Multi-Mix: OFF";
    renderCategories();
    startQuiz();
  });

  document.getElementById("goto-custom-btn").addEventListener("click", () => switchView("custom"));

  // Start Quiz Flow
  const startBtn = document.getElementById("start-quiz-btn");
  startBtn.addEventListener("click", startQuiz);

  async function startQuiz() {
    clearTimers();
    startBtn.disabled = true;
    startBtn.textContent = "Loading Quiz...";
    try {
      const data = await apiFetch("/api/quiz/start/", {
        method: "POST",
        body: JSON.stringify({
          categories: state.selectedCategories,
          difficulty: state.difficulty,
          question_count: state.questionCount,
        }),
      });
      state.activeQuiz = data;
      state.currentQIndex = 0;
      state.correctCount = 0;
      state.timeLimit = data.time_limit_seconds;
      state.secondsLeft = data.time_limit_seconds;
      state.finishing = false;

      document.getElementById("arena-category-label").textContent = data.category_label;
      document.getElementById("arena-diff-badge").textContent =
        data.difficulty.charAt(0).toUpperCase() + data.difficulty.slice(1);
      document.getElementById("arena-level-badge").textContent = `Lv. ${state.player.level || 1}`;
      document.getElementById("arena-correct-count").textContent = "0";

      const progressBar = document.getElementById("quiz-progress-bar");
      progressBar.max = data.question_count;
      progressBar.value = 1;

      switchView("arena");
      renderCurrentQuestion();
      startCountdown();
    } catch (err) {
      alert(err.message);
    } finally {
      startBtn.disabled = false;
      startBtn.textContent = "Start Quiz! 🚀";
    }
  }

  function clearTimers() {
    if (state.timerId) {
      clearInterval(state.timerId);
      state.timerId = null;
    }
    if (state.autoNextId) {
      clearTimeout(state.autoNextId);
      state.autoNextId = null;
    }
  }

  function startCountdown() {
    updateTimerDisplay();
    state.timerId = setInterval(() => {
      state.secondsLeft -= 1;
      updateTimerDisplay();
      if (state.secondsLeft <= 0) {
        clearTimers();
        finishQuiz(false);
      }
    }, 1000);
  }

  function updateTimerDisplay() {
    const badge = document.getElementById("arena-timer-badge");
    const textEl = document.getElementById("arena-timer-text");
    textEl.textContent = formatSeconds(state.secondsLeft);
    badge.classList.toggle("is-warn", state.secondsLeft <= state.timeLimit * 0.25 && state.secondsLeft > 10);
    badge.classList.toggle("is-danger", state.secondsLeft <= 10);
  }

  function renderCurrentQuestion() {
    const quiz = state.activeQuiz;
    if (!quiz) return;
    const q = quiz.questions[state.currentQIndex];
    state.answeredCurrent = false;

    const card = document.getElementById("question-card");
    card.classList.remove("is-entering");
    void card.offsetWidth;
    card.classList.add("is-entering");

    document.getElementById("arena-progress-text").textContent =
      `Question ${state.currentQIndex + 1} of ${quiz.question_count}`;
    document.getElementById("quiz-progress-bar").value = state.currentQIndex + 1;
    document.getElementById("q-topic-tag").textContent = `${q.category_emoji} ${q.category_name}`;
    document.getElementById("question-text").textContent = q.text;

    const feedback = document.getElementById("feedback-banner");
    feedback.hidden = true;
    feedback.classList.remove("is-good", "is-bad");

    const grid = document.getElementById("options-grid");
    grid.innerHTML = "";
    const letters = ["A", "B", "C", "D"];
    q.options.forEach((optText, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "option-btn";
      btn.dataset.optionIdx = idx;
      btn.innerHTML = `<span class="option-key">${letters[idx]}</span><span>${escapeHtml(optText)}</span><span class="option-status" aria-hidden="true"></span>`;
      btn.addEventListener("click", () => submitAnswer(idx));
      grid.appendChild(btn);
    });
  }

  async function submitAnswer(selectedIdx) {
    if (state.answeredCurrent || !state.activeQuiz || state.finishing) return;
    state.answeredCurrent = true;

    const q = state.activeQuiz.questions[state.currentQIndex];
    const buttons = [...document.querySelectorAll("#options-grid .option-btn")];
    buttons.forEach((b) => (b.disabled = true));

    try {
      const res = await apiFetch("/api/quiz/answer/", {
        method: "POST",
        body: JSON.stringify({
          token: state.activeQuiz.token,
          question_id: q.id,
          selected_option: selectedIdx,
        }),
      });

      if (res.is_correct) {
        state.correctCount += 1;
        document.getElementById("arena-correct-count").textContent = state.correctCount;
        buttons[selectedIdx]?.classList.add("is-correct");
        const st = buttons[selectedIdx]?.querySelector(".option-status");
        if (st) st.textContent = "✓";
        playTone("good");
      } else {
        buttons[selectedIdx]?.classList.add("is-wrong");
        const stWrong = buttons[selectedIdx]?.querySelector(".option-status");
        if (stWrong) stWrong.textContent = "✕";
        buttons[res.correct_option]?.classList.add("is-correct");
        const stRight = buttons[res.correct_option]?.querySelector(".option-status");
        if (stRight) stRight.textContent = "✓";
        playTone("bad");
      }

      const feedback = document.getElementById("feedback-banner");
      feedback.hidden = false;
      feedback.classList.toggle("is-good", res.is_correct);
      feedback.classList.toggle("is-bad", !res.is_correct);
      document.getElementById("feedback-quip").textContent = res.quip;
      document.getElementById("feedback-fact").textContent = res.fun_fact || "";

      const isLast = state.currentQIndex >= state.activeQuiz.question_count - 1;
      const nextBtn = document.getElementById("next-question-btn");
      nextBtn.textContent = isLast ? "Finish & See Stars! 🏆" : "Next Question →";

      if (document.getElementById("auto-next-checkbox").checked) {
        state.autoNextId = setTimeout(advanceQuestion, isLast ? 550 : 700);
      }
    } catch (err) {
      alert(err.message);
    }
  }

  function advanceQuestion() {
    if (state.autoNextId) {
      clearTimeout(state.autoNextId);
      state.autoNextId = null;
    }
    if (!state.activeQuiz || state.finishing) return;

    if (state.currentQIndex >= state.activeQuiz.question_count - 1) {
      finishQuiz(true);
    } else {
      state.currentQIndex += 1;
      renderCurrentQuestion();
    }
  }

  document.getElementById("next-question-btn").addEventListener("click", advanceQuestion);

  document.getElementById("quit-quiz-btn").addEventListener("click", () => {
    clearTimers();
    state.activeQuiz = null;
    switchView("lobby");
  });

  // Keyboard shortcuts during quiz (1-4 to pick options, Enter to advance)
  document.addEventListener("keydown", (e) => {
    if (views.arena.hidden || !state.activeQuiz) return;
    if (["1", "2", "3", "4"].includes(e.key) && !state.answeredCurrent) {
      submitAnswer(Number(e.key) - 1);
    } else if (e.key === "Enter" && state.answeredCurrent) {
      e.preventDefault();
      advanceQuestion();
    }
  });

  // Finish Quiz & Show Congratulations Modal
  const congratsDialog = document.getElementById("congrats-dialog");

  async function finishQuiz(completedAll) {
    if (state.finishing || !state.activeQuiz) return;
    state.finishing = true;
    clearTimers();

    const elapsed = Math.max(1, state.timeLimit - Math.max(0, state.secondsLeft));
    try {
      const data = await apiFetch("/api/quiz/finish/", {
        method: "POST",
        body: JSON.stringify({
          token: state.activeQuiz.token,
          time_taken_seconds: completedAll ? elapsed : state.timeLimit,
          completed_all: completedAll,
        }),
      });

      state.player = data.player;
      state.leaderboard = data.leaderboard;
      renderPlayer();
      showCongratsModal(data.summary);
      playTone("win");
    } catch (err) {
      alert(err.message);
      switchView("lobby");
    } finally {
      state.finishing = false;
    }
  }

  function showCongratsModal(s) {
    document.getElementById("congrats-title").textContent =
      s.completed_all ? "🎉 Congratulations!" : "⏰ Time's Up — Level Complete!";
    document.getElementById("congrats-main-msg").textContent = s.congrats_message;
    document.getElementById("congrats-funny-verdict").textContent = s.funny_verdict;
    document.getElementById("lvl-transition-text").textContent =
      `Level ${s.old_level} → Level ${s.new_level} (+${s.level_gain} Level Up!)`;
    document.getElementById("xp-earned-pill").textContent = `+${s.xp_earned} XP`;

    document.getElementById("res-correct-text").textContent =
      `${s.correct_count} / ${s.question_count} (${s.accuracy_pct}%)`;
    document.getElementById("res-acc-stars").textContent = renderStarsText(s.accuracy_stars);
    document.getElementById("res-acc-label").textContent = `Correctness Rate: ${s.accuracy_stars} / 5`;

    document.getElementById("res-time-text").textContent =
      `${formatSeconds(s.time_taken_seconds)} / ${formatSeconds(s.time_limit_seconds)}`;
    document.getElementById("res-speed-stars").textContent = renderStarsText(s.speed_stars);
    document.getElementById("res-speed-label").textContent = `Speed Rate: ${s.speed_stars} / 5`;

    document.getElementById("res-overall-text").textContent = `${s.overall_stars} / 5 ⭐`;
    document.getElementById("res-overall-stars").textContent = renderStarsText(s.overall_stars);
    const diffLabel = s.difficulty.charAt(0).toUpperCase() + s.difficulty.slice(1);
    document.getElementById("res-quiz-meta").textContent = `${s.category_label} • ${diffLabel}`;

    congratsDialog.showModal();
    launchConfetti();
  }

  congratsDialog.addEventListener("close", () => {
    congratsDialog.returnValue = "";
  });

  document.getElementById("btn-next-level").addEventListener("click", () => {
    congratsDialog.close("next");
    startQuiz();
  });

  document.getElementById("btn-retry-game").addEventListener("click", () => {
    congratsDialog.close("retry");
    startQuiz();
  });

  document.getElementById("btn-view-lb").addEventListener("click", () => {
    congratsDialog.close("leaderboard");
    switchView("leaderboard");
  });

  document.getElementById("btn-close-lobby").addEventListener("click", () => {
    congratsDialog.close("lobby");
    switchView("lobby");
  });

  // Confetti animation respecting prefers-reduced-motion
  function launchConfetti() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const canvas = document.getElementById("confetti-canvas");
    const ctx = canvas.getContext("2d");
    canvas.width = canvas.offsetWidth || 640;
    canvas.height = canvas.offsetHeight || 480;

    const colors = ["#5b4bff", "#ec4899", "#f59e0b", "#10b981", "#0ea5e9"];
    const pieces = Array.from({ length: 55 }, () => ({
      x: Math.random() * canvas.width,
      y: -20 - Math.random() * 120,
      w: 7 + Math.random() * 6,
      h: 5 + Math.random() * 5,
      vy: 2.2 + Math.random() * 3.2,
      vx: -1.4 + Math.random() * 2.8,
      rot: Math.random() * Math.PI,
      color: colors[Math.floor(Math.random() * colors.length)],
    }));

    let frame = 0;
    function tick() {
      frame += 1;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      pieces.forEach((p) => {
        p.x += p.vx;
        p.y += p.vy;
        p.rot += 0.08;
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.color;
        ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
        ctx.restore();
      });
      if (frame < 110 && congratsDialog.open) {
        requestAnimationFrame(tick);
      } else {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    }
    requestAnimationFrame(tick);
  }

  // Leaderboard rendering & filtering
  async function loadLeaderboard() {
    const cat = document.getElementById("lb-filter-cat").value || "all";
    const diff = document.getElementById("lb-filter-diff").value || "all";
    try {
      const data = await apiFetch(
        `/api/leaderboard/?category=${encodeURIComponent(cat)}&difficulty=${encodeURIComponent(diff)}`
      );
      state.leaderboard = data;
      renderLeaderboard();
    } catch {
      renderLeaderboard();
    }
  }

  function renderLeaderboard() {
    const runsBody = document.getElementById("lb-runs-body");
    const playersBody = document.getElementById("lb-players-body");

    const runs = state.leaderboard.top_runs || [];
    runsBody.innerHTML = runs.length
      ? runs
          .map(
            (r) => `
        <tr>
          <th>#${r.rank}</th>
          <td data-label="Player">${r.avatar} ${escapeHtml(r.player_name)} <small>(Lv.${r.player_level})</small></td>
          <td data-label="Quiz">${escapeHtml(r.category_label)}</td>
          <td data-label="Mode">${r.difficulty.toUpperCase()}</td>
          <td data-label="Score"><strong>${r.correct_count}/${r.question_count}</strong> (${r.accuracy_pct}%)</td>
          <td data-label="Time">${formatSeconds(r.time_taken_seconds)}</td>
          <td data-label="Stars">⭐ ${r.overall_stars}/5</td>
        </tr>`
          )
          .join("")
      : `<tr><td colspan="7">No runs recorded yet for this filter—play a quiz to claim #1! 🏆</td></tr>`;

    const players = state.leaderboard.top_players || [];
    playersBody.innerHTML = players.length
      ? players
          .map(
            (p) => `
        <tr>
          <th>#${p.rank}</th>
          <td data-label="Player">${p.avatar} ${escapeHtml(p.display_name)}</td>
          <td data-label="Level">Lv. ${p.level} • ${escapeHtml(p.level_title)}</td>
          <td data-label="XP">${p.xp} XP</td>
          <td data-label="Quizzes">${p.total_quizzes}</td>
          <td data-label="Accuracy">${p.accuracy_percent}%</td>
          <td data-label="Best Stars">⭐ ${p.best_stars}/5</td>
        </tr>`
          )
          .join("")
      : `<tr><td colspan="7">Finish your first quiz to enter the Level Leaderboard! 🚀</td></tr>`;
  }

  document.getElementById("lb-filter-cat").addEventListener("change", loadLeaderboard);
  document.getElementById("lb-filter-diff").addEventListener("change", loadLeaderboard);
  document.getElementById("lb-refresh-btn").addEventListener("click", loadLeaderboard);

  document.querySelectorAll("[data-lb-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.lbTab;
      document.querySelectorAll("[data-lb-tab]").forEach((t) => {
        const active = t === tab;
        t.classList.toggle("is-active", active);
        t.setAttribute("aria-selected", active ? "true" : "false");
      });
      document.getElementById("lb-runs-panel").hidden = target !== "runs";
      document.getElementById("lb-players-panel").hidden = target !== "players";
    });
  });

  // Profile Modal + light-dismiss fallback (per modern-web-guidance)
  const profileDialog = document.getElementById("profile-dialog");
  let chosenAvatar = state.player.avatar || "🦊";

  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    profileDialog.addEventListener("pointerdown", (e) => {
      pressedOutside = outside(e, profileDialog);
    });
    profileDialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && outside(e, profileDialog)) profileDialog.close();
    });
  }

  profileDialog.addEventListener("close", () => {
    profileDialog.returnValue = "";
  });

  function renderAvatarPicker() {
    const grid = document.getElementById("avatar-grid");
    grid.innerHTML = "";
    state.avatars.forEach((av) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `avatar-choice${av === chosenAvatar ? " is-selected" : ""}`;
      btn.textContent = av;
      btn.addEventListener("click", () => {
        chosenAvatar = av;
        renderAvatarPicker();
      });
      grid.appendChild(btn);
    });
  }

  document.getElementById("open-profile-btn").addEventListener("click", () => {
    chosenAvatar = state.player.avatar || "🦊";
    document.getElementById("profile-name-input").value = state.player.display_name || "Quiz Explorer";
    renderAvatarPicker();
    profileDialog.showModal();
  });

  document.getElementById("save-profile-btn").addEventListener("click", async () => {
    const name = document.getElementById("profile-name-input").value.trim();
    if (!name) return;
    try {
      const res = await apiFetch("/api/profile/", {
        method: "POST",
        body: JSON.stringify({ display_name: name, avatar: chosenAvatar }),
      });
      state.player = res.player;
      renderPlayer();
      profileDialog.close("saved");
    } catch (err) {
      alert(err.message);
    }
  });

  // Custom Quiz Builder
  const customList = document.getElementById("custom-questions-list");
  function addCustomQuestionRow() {
    const idx = customList.children.length + 1;
    const card = document.createElement("div");
    card.className = "custom-q-item";
    card.innerHTML = `
      <div class="custom-q-item-head">
        <strong>Question #${idx}</strong>
        <button type="button" class="btn-ghost btn-sm remove-custom-q">Remove</button>
      </div>
      <input type="text" class="cq-text" placeholder="Type your question here..." required>
      <div class="custom-opts-grid">
        <input type="text" class="cq-opt" placeholder="Option A" required>
        <input type="text" class="cq-opt" placeholder="Option B" required>
        <input type="text" class="cq-opt" placeholder="Option C" required>
        <input type="text" class="cq-opt" placeholder="Option D" required>
      </div>
      <div class="custom-opts-grid">
        <select class="cq-correct" aria-label="Correct option">
          <option value="0">Correct: Option A</option>
          <option value="1">Correct: Option B</option>
          <option value="2">Correct: Option C</option>
          <option value="3">Correct: Option D</option>
        </select>
        <input type="text" class="cq-fact" placeholder="Optional funny fact shown after answering">
      </div>
    `;
    card.querySelector(".remove-custom-q").addEventListener("click", () => {
      if (customList.children.length > 1) {
        card.remove();
      }
    });
    customList.appendChild(card);
  }

  addCustomQuestionRow();
  document.getElementById("add-custom-q-btn").addEventListener("click", addCustomQuestionRow);

  document.getElementById("custom-quiz-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msgEl = document.getElementById("custom-form-msg");
    msgEl.classList.remove("is-ok");
    msgEl.textContent = "Saving your custom quiz...";

    const questions = [...customList.querySelectorAll(".custom-q-item")].map((row) => ({
      text: row.querySelector(".cq-text").value.trim(),
      options: [...row.querySelectorAll(".cq-opt")].map((inp) => inp.value.trim()),
      correct_option: Number(row.querySelector(".cq-correct").value),
      fun_fact: row.querySelector(".cq-fact").value.trim(),
    }));

    try {
      const res = await apiFetch("/api/custom-quiz/", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("custom-name").value.trim(),
          emoji: document.getElementById("custom-emoji").value.trim() || "🌟",
          tagline: document.getElementById("custom-tagline").value.trim(),
          difficulty: document.getElementById("custom-difficulty").value,
          questions,
        }),
      });
      state.categories = res.categories;
      state.selectedCategories = [res.created_slug];
      state.difficulty = document.getElementById("custom-difficulty").value;
      document.querySelectorAll(".mode-card").forEach((c) => {
        const active = c.dataset.difficulty === state.difficulty;
        c.classList.toggle("is-selected", active);
        c.setAttribute("aria-checked", active ? "true" : "false");
      });
      renderCategories();
      msgEl.classList.add("is-ok");
      msgEl.textContent = `Saved ${res.created_count} custom question(s)! Launching your quiz...`;
      setTimeout(() => {
        msgEl.textContent = "";
        startQuiz();
      }, 450);
    } catch (err) {
      msgEl.textContent = err.message;
    }
  });

  // Navigation & Sound Controls
  document.querySelectorAll(".nav-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      clearTimers();
      state.activeQuiz = null;
      switchView(btn.dataset.nav);
    });
  });

  document.getElementById("brand-home-btn").addEventListener("click", () => {
    clearTimers();
    state.activeQuiz = null;
    switchView("lobby");
  });

  const soundBtn = document.getElementById("sound-toggle-btn");
  soundBtn.addEventListener("click", () => {
    state.soundOn = !state.soundOn;
    soundBtn.textContent = state.soundOn ? "🔊" : "🔇";
  });

  // Initial render
  document.getElementById("lobby-funny-tip").textContent =
    FUNNY_TIPS[Math.floor(Math.random() * FUNNY_TIPS.length)];
  renderPlayer();
  renderCategories();
  renderLeaderboard();
})();
