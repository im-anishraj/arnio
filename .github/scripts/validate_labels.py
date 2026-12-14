import os
import sys

import yaml

TEMPLATES_DIR = ".github/ISSUE_TEMPLATE"
LABELS_FILE = ".github/labels.yml"


def get_active_labels():
    with open(LABELS_FILE) as f:
        data = yaml.safe_load(f)
    labels = set()
    for category, group in data.items():
        if category == "legacy":
            continue
        if isinstance(group, list):
            for item in group:
                if isinstance(item, str):
                    labels.add(item)
    return labels


def get_template_labels():
    used = {}
    for fname in os.listdir(TEMPLATES_DIR):
        if not fname.endswith(".yml"):
            continue
        path = os.path.join(TEMPLATES_DIR, fname)
        with open(path) as f:
            data = yaml.safe_load(f)
        if isinstance(data.get("labels"), list):
            used[fname] = data["labels"]
    return used


def main():
    active = get_active_labels()
    templates = get_template_labels()
    errors = []

    for fname, labels in templates.items():
        for label in labels:
            if label not in active:
                errors.append(f"  [{fname}] unknown or legacy label: '{label}'")

    if errors:
        print("Label mismatch found:")
        for e in errors:
            print(e)
        sys.exit(1)
    else:
        print("All template labels match the active labels.")


if __name__ == "__main__":
    main()
