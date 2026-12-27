// Educational hub (#/learn): concise student-friendly ML preprocessing articles + glossary.

import { escapeHtml } from "../ui.js";

const ARTICLES = [
  {
    id: "leakage",
    title: "Leakage & Split-Before-Transform",
    paragraphs: [
      "Data leakage happens when information from the test set sneaks into training decisions. That makes test accuracy look great in the lab, but real-world performance disappoints.",
      "DataCraft prevents this by splitting into train and test first. Outlier thresholds, encoders, scalers, log shifts, and feature selectors are ALL fit strictly on the training split and then applied unchanged to the test split.",
    ],
    bullets: [
      "Train set: teaches the preprocessing transforms and the model.",
      "Test set: simulates unseen future data — never fit on it.",
      "Duplicates are removed before splitting so identical rows cannot land in both sets.",
    ],
  },
  {
    id: "stratify",
    title: "Stratification",
    paragraphs: [
      "A random split can accidentally put too few examples of a rare class into the test set. Stratification keeps class proportions roughly identical in both train and test splits.",
      "Stratification only makes sense for discrete classification targets. For regression (continuous numbers like house prices), DataCraft automatically ignores it and records a warning.",
    ],
  },
  {
    id: "missing",
    title: "Missing-Value Strategies",
    paragraphs: [
      "Most machine learning algorithms crash if given NaN values. Choosing the right strategy depends on column type and how many values are missing:",
    ],
    bullets: [
      "Mean / Median (numeric only): median is safer when extreme outliers pull the mean.",
      "Mode: fills with the most frequent value — works well for categorical columns.",
      "Delete: drops rows with missing values when few rows are affected.",
      "Flag: adds a binary {col}_missing_flag column so models know a value was absent. Note: Flag alone does NOT impute NaNs, so the final ML-readiness gate still rejects remaining NaNs.",
    ],
  },
  {
    id: "outliers",
    title: "Outliers (IQR, Z-score, Winsorize)",
    paragraphs: [
      "Extreme values can skew averages, distort linear models, and confuse scaling. DataCraft lets you combine three methods in deterministic order: IQR → Z-score → Winsorize.",
    ],
    bullets: [
      "IQR (Interquartile Range): drops training rows outside [Q1 − 1.5×IQR, Q3 + 1.5×IQR].",
      "Z-score: drops training rows where |z| ≥ 3. Constant or all-NaN columns are safely skipped with a warning.",
      "Winsorize: instead of deleting rows, caps values at the 5th and 95th percentiles learned from the training split and clips BOTH train and test.",
    ],
  },
  {
    id: "encoding",
    title: "Encoding & Unseen Categories",
    paragraphs: [
      "Models compute math on numbers, not strings like 'Dhaka' or 'Fiber'. Categorical encoding translates text labels into numeric columns.",
    ],
    bullets: [
      "One-Hot Encoding: creates a binary 0/1 column per training category. If the test set has a brand-new category, it cleanly receives all zeros.",
      "Label Encoding: assigns each training category an integer. Missing values become an explicit <MISSING> category (never 'nan'). Unseen test categories map to -1 with a warning.",
    ],
  },
  {
    id: "scaling",
    title: "Scaling & Log Shifts",
    paragraphs: [
      "When income ranges from 20,000 to 200,000 while age ranges from 18 to 70, distance-based and linear models can overweight the larger-scale column.",
    ],
    bullets: [
      "Min-Max: rescales training values into [0, 1].",
      "Standard (Z-score): centers training values at mean 0 with standard deviation 1.",
      "Log transform: compresses right-skewed positive features (like prices). If values can be ≤ 0, DataCraft computes one shift on the training split and clips lower test values up to train_min.",
    ],
  },
  {
    id: "selection",
    title: "Feature Selection (PSO & RFE)",
    paragraphs: [
      "More features are not always better — noisy columns slow training and hurt generalization. DataCraft selects features strictly on the training split after encoding.",
    ],
    bullets: [
      "Hybrid PSO: combines particle swarm search with Mutual Information scores to find high-scoring subsets quickly.",
      "Standard PSO: explores subsets purely via 3-fold cross-validation fitness.",
      "RFE (Recursive Feature Elimination): repeatedly fits a model and removes the weakest features until target_count remain.",
    ],
  },
  {
    id: "target",
    title: "Target Handling",
    paragraphs: [
      "Sometimes the target column itself benefits from transformation before training:",
    ],
    bullets: [
      "None: leave target unchanged.",
      "Log (numeric only): stabilizes heavily skewed regression targets using a single train-fitted shift.",
      "Label: encodes string classes (like 'yes'/'no') into integers, mapping unseen test labels to -1.",
    ],
  },
  {
    id: "glossary",
    title: "Glossary",
    bullets: [
      "Data Leakage: Using test-set information during training or preprocessing.",
      "Manifest: JSON audit record saved beside every run (versions, SHA-256, warnings, row counts).",
      "SHA-256: Cryptographic fingerprint verifying the exact input dataset bytes.",
      "ML-Ready Gate: Final check guaranteeing zero NaN or inf values remain in any exported split.",
      "Stratified Split: Train/test split preserving class label proportions.",
      "Winsorization: Clipping extreme values to percentile bounds instead of deleting rows.",
    ],
  },
];

export function renderLearnView(root) {
  let activeId = ARTICLES[0].id;

  function render() {
    const active = ARTICLES.find((a) => a.id === activeId) || ARTICLES[0];

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Learn Preprocessing</h1>
          <p>Short, practical guides for every stage of DataCraft's leakage-safe pipeline.</p>
        </div>
      </div>

      <div class="learn-layout">
        <aside class="card" style="padding:12px;">
          <nav class="learn-nav" aria-label="Learning topics">
            ${ARTICLES.map(
              (a) =>
                `<button type="button" class="${a.id === active.id ? "active" : ""}" data-article="${escapeHtml(a.id)}">${escapeHtml(a.title)}</button>`,
            ).join("")}
          </nav>
        </aside>

        <article class="card learn-article">
          <h2>${escapeHtml(active.title)}</h2>
          ${(active.paragraphs || []).map((p) => `<p>${escapeHtml(p)}</p>`).join("")}
          ${
            active.bullets
              ? `<ul>${active.bullets.map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul>`
              : ""
          }
        </article>
      </div>
    `;

    root.querySelectorAll("[data-article]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeId = btn.getAttribute("data-article");
        render();
      });
    });
  }

  render();
}
