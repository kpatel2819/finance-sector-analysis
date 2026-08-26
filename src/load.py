import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

def get_engine():
    user = os.getenv('DB_USER')
    password = os.getenv('DB_PASSWORD')
    host = os.getenv('DB_HOST')
    port = os.getenv('DB_PORT')
    db = os.getenv('DB_NAME')
    connection_string = f'postgresql://{user}:{password}@{host}:{port}/{db}'
    return create_engine(connection_string)

def load_contributions(contributions, engine):
    with engine.begin() as conn:
        for c in contributions:
            conn.execute(text("""
            INSERT INTO raw_contributions 
                (sub_id, race_id, candidate_id, committee_id, contributor_name, contributor_employer, comtributor_occupation, contribution_name, contributor_employer, contributor_occupation, contribution_receipt_name, contribution_receipt_date)
            VALUES 
                    (:sub_id, :race_id, :candidate_id, :committee_id,
                     :contributor_name, :contributor_employer, :contributor_occupation,
                     :contribution_receipt_amount, :contribution_receipt_date)
                ON CONFLICT (sub_id) DO NOTHING
            """), {
                'sub_id': int(c['sub_id']),
                'race_id': c['race_id'],
                'candidate_id': c['candidate_id'],
                'committee_id': c['committee_id'],
                'contributor_name': c['contributor_name'],
                'contributor_employer': c['contributor_employer'],
                'contributor_occupation': c['contributor_occupation'],
                'contribution_receipt_amount': c['contribution_receipt_amount'],
                'contribution_receipt_date': c['contribution_receipt_date'],
            })
    print(f"Loaded {len(contributions)} contributions (duplicates skipped)")

if __name__ == '__main__' :
    from extract import extract_contributions
    engine = get_engine()
    results = extract_contributions('S2GA00225', '2022')
    load_contributions(results, engine)