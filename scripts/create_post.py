"""Create one draft carousel; never overwrite an existing package."""
import argparse
from common import ROOT, Invalid, iso_date, scaffold

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--category", default="spiritual-knowledge")
    parser.add_argument("--slide-count", type=int)
    parser.add_argument("--publish-time")
    parser.add_argument("--root", type=__import__("pathlib").Path, default=ROOT)
    a = parser.parse_args()
    try:
        print(scaffold(a.root.resolve(), iso_date(a.date), a.topic, a.category, a.slide_count, a.publish_time))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
