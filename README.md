# canyoueatthis

How much allergen info do NYC restaurants actually put online? This is our Big Data final project (NYU, Fall 2026).

## Setup

We use Python 3.10 or newer. From the project folder:

```
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Only needed for `--render` (menus built by JavaScript): download the browser once.

```
playwright install chromium
```

Check it worked:

```
python -c "import requests, bs4; print('ok')"
```

You need to run the `source` line again each time you open a new terminal. The `.venv/` folder is not committed, so everyone builds their own from `requirements.txt`. If you add a package, add it to `requirements.txt` too.

## Getting the raw data

The raw restaurant file is too big for GitHub (about 159 MB, and GitHub stops at 100 MB), so it is **not** in the repo. For now we can each keep our own copy, don't commit it. Once we figure out database stuff we can obviously make this more seamless.

**The dataset:** [DOHMH NYC Restaurant Inspection Results](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j/about_data) from NYC Open Data.

**Use our Nov 10 copy, not a fresh download.** NYC Open Data updates every day and only gives you the newest version, so a new download won't match ours. Grab the file from our shared Drive folder instead: [Download from Drive](https://drive.google.com/file/d/1jy55Gz5XnkB20yfPmWjm_Tm6InAwjtSt/view?usp=sharing)

**Where to put it:**

```
canyoueatthis/
└── data/
    └── raw/
        └── DOHMH_New_York_City_Restaurant_Inspection_Results_20261110.csv
```

Make the `data/raw` folders if they aren't there yet, and keep the filename exactly the same.

**Quick check that it worked:**

```python
df = pd.read_csv(RAW_PATH, dtype={"CAMIS": str, "ZIPCODE": str, "PHONE": str}, low_memory=False)
print(df.shape)  # should be (295292, 27)
```

If the numbers are different, you've got a different version of the file.

## Please never commit

- the raw data (`data/raw/`)
- API keys (`.env`)
- your virtual environment (`.venv/`)

These are already in `.gitignore`, so you're covered as long as you don't force-add them.

Also, don't edit the raw CSV. All our cleaning happens in code and gets saved to new files.
