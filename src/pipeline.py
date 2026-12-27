from extract import extract_all
from load import load_contributions, get_engine
 
def run_pipeline():
    engine = get_engine()
    for contributions in extract_all():
        load_contributions(contributions, engine)
    print("pipeline complete")
 
if __name__ == "__main__":
    run_pipeline()
    