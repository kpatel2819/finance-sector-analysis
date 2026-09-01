import requests

api_key = 'fZZQeEwx1hqIEbdUbxp49mMq9bkC5XGcVFGluAFi'

lookups = [
    ("tester", "S", "MT"),
    ("sheehy", "S", "MT"),
    ("warnock", "S", "GA"),
    ("walker", "S", "GA"),
]

def find_candidates():
    for name, office, state in lookups:
        resp = requests.get(
            "https://api.open.fec.gov/v1/candidates/",
            params={
                "name": name,
                "office": office,
                "state": state,
                "api_key": 'fZZQeEwx1hqIEbdUbxp49mMq9bkC5XGcVFGluAFi'
            },
        )
        data = resp.json()
        print(f"--- {name} ---")
        for candidate in data["results"]:
            print(candidate["candidate_id"], candidate["name"], candidate["election_years"])

find_candidates()

#