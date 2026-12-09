/**
 * Interactive static demo for TalentLens AI GitHub Pages showcase.
 * Preloaded with real screening outputs from the Flask + Scikit-learn backend
 * and allows live recalculation of weighted scores & CSV export in-browser.
 */

const SAMPLE_JOB = {
  title: "Python & Machine Learning Engineer",
  company: "TalentLens Labs",
  location: "Bengaluru / Hybrid",
  minExperience: 2.0,
  requiredEducation: "Bachelor's Degree",
  requiredSkills: [
    "Python",
    "Flask",
    "SQL",
    "MySQL",
    "Scikit-learn",
    "NLP",
    "Pandas",
    "NumPy",
    "Git",
  ],
};

const SAMPLE_CANDIDATES = [
  {
    id: 1,
    name: "Aarav Sharma",
    email: "aarav.sharma@example.com",
    file: "aarav_sharma_ml_engineer.pdf",
    experience: 4.0,
    education: "B.Tech in Computer Science & Engineering",
    similarityScore: 23.84,
    skillScore: 100.0,
    experienceScore: 100.0,
    educationScore: 100.0,
    matchedSkills: ["Python", "Flask", "SQL", "MySQL", "Scikit-learn", "NLP", "Pandas", "NumPy", "Git"],
    missingSkills: [],
    preferredMatched: ["Docker", "AWS", "TensorFlow"],
    status: "Shortlisted",
  },
  {
    id: 2,
    name: "Priya Nair",
    email: "priya.nair@example.com",
    file: "priya_nair_backend_dev.docx",
    experience: 2.5,
    education: "Bachelor of Engineering in IT",
    similarityScore: 8.01,
    skillScore: 55.56,
    experienceScore: 100.0,
    educationScore: 100.0,
    matchedSkills: ["Python", "Flask", "SQL", "MySQL", "Git"],
    missingSkills: ["Scikit-learn", "NLP", "Pandas", "NumPy"],
    preferredMatched: [],
    status: "New",
  },
  {
    id: 3,
    name: "Rohan Verma",
    email: "rohan.verma@example.com",
    file: "rohan_verma_junior_analyst.pdf",
    experience: 0.0,
    education: "B.Sc in Statistics",
    similarityScore: 5.15,
    skillScore: 44.44,
    experienceScore: 0.0,
    educationScore: 100.0,
    matchedSkills: ["Python", "SQL", "Pandas", "Git"],
    missingSkills: ["Flask", "MySQL", "Scikit-learn", "NLP", "NumPy"],
    preferredMatched: [],
    status: "New",
  },
];

let scoreChartInstance = null;

document.addEventListener("DOMContentLoaded", () => {
  initWeightSliders();
  initStaticStatusChart();
  recalculateAndRender();

  const csvBtn = document.getElementById("downloadDemoCsvBtn");
  if (csvBtn) {
    csvBtn.addEventListener("click", downloadDemoCsv);
  }
});

function getCurrentWeights() {
  const sim = parseFloat(document.getElementById("wSim")?.value ?? 40);
  const skill = parseFloat(document.getElementById("wSkill")?.value ?? 35);
  const exp = parseFloat(document.getElementById("wExp")?.value ?? 15);
  const edu = parseFloat(document.getElementById("wEdu")?.value ?? 10);
  const sum = sim + skill + exp + edu;
  return { sim, skill, exp, edu, sum };
}

function computeFinalScore(cand, weights) {
  if (weights.sum <= 0) return 0;
  const raw =
    cand.similarityScore * weights.sim +
    cand.skillScore * weights.skill +
    cand.experienceScore * weights.exp +
    cand.educationScore * weights.edu;
  return Math.round((raw / weights.sum) * 100) / 100;
}

function getRankedCandidates() {
  const weights = getCurrentWeights();
  return SAMPLE_CANDIDATES.map((c) => ({
    ...c,
    finalScore: computeFinalScore(c, weights),
  }))
    .sort((a, b) => b.finalScore - a.finalScore)
    .map((c, idx) => ({ ...c, rank: idx + 1 }));
}

function initWeightSliders() {
  const ids = ["wSim", "wSkill", "wExp", "wEdu"];
  ids.forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener("input", recalculateAndRender);
    }
  });

  const resetBtn = document.getElementById("resetDemoWeightsBtn");
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      document.getElementById("wSim").value = 40;
      document.getElementById("wSkill").value = 35;
      document.getElementById("wExp").value = 15;
      document.getElementById("wEdu").value = 10;
      recalculateAndRender();
    });
  }
}

function recalculateAndRender() {
  const weights = getCurrentWeights();
  document.getElementById("wSimVal").textContent = `${weights.sim}%`;
  document.getElementById("wSkillVal").textContent = `${weights.skill}%`;
  document.getElementById("wExpVal").textContent = `${weights.exp}%`;
  document.getElementById("wEduVal").textContent = `${weights.edu}%`;

  const totalEl = document.getElementById("demoWeightTotal");
  if (totalEl) {
    totalEl.textContent = `Weight Sum: ${weights.sum}% (auto-normalized)`;
  }

  const ranked = getRankedCandidates();
  renderRankingTable(ranked);
  renderScoreChart(ranked);
}

function renderRankingTable(ranked) {
  const tbody = document.getElementById("demoRankingBody");
  if (!tbody) return;

  tbody.innerHTML = ranked
    .map((c) => {
      const scoreCls =
        c.finalScore >= 65 ? "score-high" : c.finalScore >= 40 ? "score-mid" : "score-low";
      const matchedHtml = c.matchedSkills
        .slice(0, 5)
        .map((s) => `<span class="skill-badge skill-matched">${s}</span>`)
        .join("");
      const missingHtml =
        c.missingSkills.length > 0
          ? c.missingSkills
              .slice(0, 4)
              .map((s) => `<span class="skill-badge skill-missing">${s}</span>`)
              .join("")
          : '<span class="small text-success fw-medium">None missing</span>';

      return `
        <tr>
          <td><span class="badge bg-dark">#${c.rank}</span></td>
          <td>
            <div class="fw-semibold">${c.name}</div>
            <div class="small text-muted">${c.email} &bull; ${c.file}</div>
          </td>
          <td class="small"><strong>${c.experience.toFixed(1)}</strong> yrs</td>
          <td class="small">${c.similarityScore.toFixed(2)}%</td>
          <td class="small">${c.skillScore.toFixed(2)}%</td>
          <td><span class="score-pill ${scoreCls}">${c.finalScore.toFixed(2)}%</span></td>
          <td>${matchedHtml}</td>
          <td>${missingHtml}</td>
          <td><span class="badge bg-secondary-subtle text-dark">${c.status}</span></td>
        </tr>
      `;
    })
    .join("");
}

function renderScoreChart(ranked) {
  const canvas = document.getElementById("demoScoreChart");
  if (!canvas || typeof Chart === "undefined") return;

  const labels = ranked.map((c) => `#${c.rank} ${c.name}`);
  const data = ranked.map((c) => c.finalScore);

  if (scoreChartInstance) {
    scoreChartInstance.data.labels = labels;
    scoreChartInstance.data.datasets[0].data = data;
    scoreChartInstance.update();
    return;
  }

  scoreChartInstance = new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Weighted Match Score (%)",
          data,
          backgroundColor: ["#4f46e5", "#3b82f6", "#8b5cf6"],
          borderRadius: 8,
          maxBarThickness: 56,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: { beginAtZero: true, max: 100 },
        x: { grid: { display: false } },
      },
    },
  });
}

function initStaticStatusChart() {
  const canvas = document.getElementById("demoStatusChart");
  if (!canvas || typeof Chart === "undefined") return;

  new Chart(canvas, {
    type: "doughnut",
    data: {
      labels: ["New", "Shortlisted", "Under Review", "Interview Scheduled"],
      datasets: [
        {
          data: [2, 1, 0, 0],
          backgroundColor: ["#6366f1", "#10b981", "#3b82f6", "#f59e0b"],
          borderColor: "#ffffff",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 12, padding: 12 } },
      },
    },
  });
}

function downloadDemoCsv() {
  const ranked = getRankedCandidates();
  const lines = [
    ["Rank", "Candidate", "Email", "Experience (Yrs)", "Similarity (%)", "Skill Score (%)", "Final Score (%)", "Matched Skills", "Missing Skills", "Status"],
    ...ranked.map((c) => [
      c.rank,
      c.name,
      c.email,
      c.experience.toFixed(1),
      c.similarityScore.toFixed(2),
      c.skillScore.toFixed(2),
      c.finalScore.toFixed(2),
      `"${c.matchedSkills.join(", ")}"`,
      `"${c.missingSkills.join(", ")}"`,
      c.status,
    ]),
  ];
  const csvContent = lines.map((row) => row.join(",")).join("\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "talentlens_ai_sample_screening_report.csv";
  link.click();
  URL.revokeObjectURL(url);
}
