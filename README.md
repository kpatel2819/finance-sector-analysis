# Campaign Money by Industry

Shows which industries fund candidates in six federal races: the Georgia, Montana and Ohio Senate races from 2022 to 2026, plus two Georgia House races.

The FEC publishes every large campaign contribution, but only lists each donor's employer and job, not their industry. This project sorts 92,313 contributions of $1,000 or more into industries and charts them on one page where you can compare the candidates in each race.

**Example:** in Georgia's 2026 Senate race, 7.4% of Jon Ossoff's money came from the legal industry, compared with 1.9% of Mike Collins's. This is partial data, through October 14 for Ossoff and June 30 for Collins.

<img width="1465" height="795" alt="Screenshot 2026-12-27 at 7 50 27 PM" src="https://github.com/user-attachments/assets/a90392e0-622e-48e8-bb95-825003a76787" />


## How it works

FEC API → Python → Postgres → dbt → HTML report

- **FEC API** supplies the contributions to each candidate's main campaign committee
- **Python** downloads them month by month, waiting out rate limits and retrying failed requests
- **Postgres** holds the raw contributions, with no duplicates when the pipeline is run again
- **dbt** matches donors to 19 sectors using 153 keywords, then totals and tests the data
- **report.py** builds `results.html`, with charts in dollars or as a share of each candidate's money

## Data problems I handled

- **Several committees per candidate:** the first one listed can be the wrong one, so I look up the main committee for that election
- **Double-reported money:** joint fundraisers report the same gift twice, so I use the FEC's individual contributions filter
- **"NONE" as an employer:** many retired donors write this, so I check their occupation when the employer doesn't match
- **Keywords inside other words:** "law" matched "Lawrence", so only whole words count

## Run it

You'll need Python 3.10, Postgres, a free [FEC API key](https://api.open.fec.gov/developers/) and a dbt profile named `fec_dbt` that points to your database. Copy `.env.example` to `.env` and fill it in.

```bash
createdb fec_pipeline
psql fec_pipeline -f create_table.sql
pip install -r requirements.txt
python src/pipeline.py
cd fec_dbt && dbt build && cd ..
python src/report.py
```

The full download takes over an hour because of the FEC's request limit. For a quick test, keep one candidate in `fec_dbt/seeds/races.csv`.

## Limits

- Counts only contributions of $1,000 or more, so small donors are left out
- Industries are matched by keyword, so some are wrong, and 16–51% of each Senate candidate's money is unclassified
- The 2026 races are partial, because some reports weren't in the FEC data yet
- The two House races have too few contributions on one side to compare
- These are not official campaign totals
