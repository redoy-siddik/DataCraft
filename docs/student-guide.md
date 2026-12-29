# DataCraft — 10-Minute Student Guide

Welcome to **DataCraft**! This walkthrough takes you from launching the app to
training your first leakage-safe scikit-learn model in about 10 minutes.

## 1. Create Your Local Account

1. Open **DataCraft** from the Start Menu.
2. Click **Create Account**.
3. Pick a username (at least 3 characters) and password (at least 8 characters).
   No email or phone number is required — your account lives strictly on this PC.

## 2. Import a Teaching Dataset

1. Go to **Datasets** in the left sidebar.
2. On the **Student Performance** card (*Teaching dataset*), click **Import Dataset**.
3. In the green success banner, click **Generate profile** first if you want to
   explore distributions, missing values, and duplicates inside the built-in viewer,
   then click **Configure pipeline →**.

## 3. Walk Through the 9-Step Wizard (Recommended Choices)

| Step | Recommended Setting | Why |
|------|---------------------|-----|
| **1. Quality** | `study_hours` → **Median**, `attendance_pct` → **Median**, `department` → **Mode**; **Remove duplicates** ON; `department` & `tutoring` → **lowercase** | Median resists outliers; mode handles text; lowercasing merges `"CS"` and `"cs"`; dedup stops identical rows from leaking across train and test. |
| **2. Delete Columns** | Check `student_id` | IDs carry no generalizable pattern and cause overfitting. |
| **3. Target Column** | Select `passed` | That is the label we want to predict (classification). |
| **4. Split** | **80% train / 20% test**, **Stratify** ON, seed `42` | Splitting *before* scaling/encoding prevents data leakage. Stratification keeps pass/fail ratios balanced in both splits. |
| **5. Outliers** | Optional (try **Winsorize** on `study_hours`) | Caps extreme values at the training 5th/95th percentiles and clips both splits without dropping rows. |
| **6. Encoding** | `department` & `tutoring` → **One-Hot** | Turns categories into 0/1 indicator columns. Unseen test categories safely become all zeros. |
| **7. Scaling** | `study_hours`, `attendance_pct`, `previous_score`, `sleep_hours` → **Min-Max** | Puts numeric columns on a comparable scale using training-set statistics only. |
| **8. Feature Selection** | Optional: enable **Hybrid PSO** or **RFE** | Drops noisy encoded features using training-split cross-validation. |
| **9. Target Handling** | **Label encode** | Maps `"no"`/`"yes"` to `0`/`1` integers cleanly for scikit-learn. |

On **Review & Run**, inspect the 9 human-readable cards (expand **Raw JSON (advanced)**
only if you want to copy the canonical config) and click **Run Pipeline**.

## 4. Download Your ML-Ready Splits

When the run finishes, open **Run Details** and click any of the 6 download cards
(in the desktop app you can choose a folder or configure a default folder in
**Settings → Downloads**):

- **`separated.zip`** — contains `X_train.csv`, `X_test.csv`, `y_train.csv`, `y_test.csv` (recommended for training!)
- **`combined.csv`** — train + test rows with target and `_split` column

Click **Generate Clean Profile** to verify the cleaned splits in the in-app report viewer.

## 5. Load Into scikit-learn

Unzip `separated.zip` into your notebook/project folder and run:

```python
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report

X_train = pd.read_csv("X_train.csv")
X_test = pd.read_csv("X_test.csv")
y_train = pd.read_csv("y_train.csv")["passed"]
y_test = pd.read_csv("y_test.csv")["passed"]

model = RandomForestClassifier(random_state=42)
model.fit(X_train, y_train)

preds = model.predict(X_test)
print("Accuracy:", accuracy_score(y_test, preds))
print(classification_report(y_test, preds))
```

## Warning-Explainer Quick Reference

| Warning Prefix | What Happened |
|----------------|---------------|
| `Stratify ignored for regression` | Continuous targets cannot be stratified; random split used. |
| `Stratify skipped` | Too few rows per class (or split smaller than class count); fell back to unstratified split. |
| `Log transform` | Single shift fit on train; test values below `train_min` clipped to avoid `NaN`/`-inf`. |
| `Z-score outlier filter` | Constant or all-NaN column skipped safely; NaN rows kept. |
| `IQR outlier filter` | Rows beyond 1.5×IQR filtered on train only; NaN rows kept. |
| `One-hot encoding` | Unseen test categories encoded as all-zero indicator rows. |
| `Label encoding` | Unseen test categories mapped to `-1`; missing values use `<MISSING>`. |
| `Feature selection target_count` | Requested `k` exceeded encoded feature count and was auto-clamped. |
| `Removed ... duplicate row(s)` | Exact duplicates dropped before splitting to prevent leakage. |
| `Pruned deleted column` | Stale column reference removed automatically because it was in Delete Columns. |

## FAQ

- **Where are my files stored?**
  Inside `%LOCALAPPDATA%\DataCraft` on this PC only. Nothing is synced to the cloud.
- **I am switching lab computers — how do I take my work?**
  Download `separated.zip` (and any HTML report you want to keep) onto your USB drive
  or personal folder before leaving the PC.
- **Why can't I see my friend's datasets on the same PC?**
  Accounts are isolated locally per machine. Each student logs in with their own username.
- **Why did the app sign me out automatically?**
  For shared-lab safety, DataCraft signs out after 30 minutes of inactivity (with a
  60-second warning). It never signs you out while a run or profiling job is active.
