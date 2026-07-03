"""
Auto-generates Instagram captions + hashtags from a video filename.
Called by instagram_poster.py before posting.
"""

import re

FOLLOW_CTA = "Follow @rhythmiqofficial"

# Per-category hashtag sets
CATEGORY_TAGS = {
    "restaurant": [
        "#restauranttech", "#restaurantindustry", "#foodservice",
        "#restaurantowner", "#restaurantmanagement", "#diningexperience",
        "#restauranttips", "#hospitalitytech", "#foodbiz",
    ],
    "voice-ai": [
        "#voiceai", "#conversationalai", "#aiagent", "#voicetech",
        "#artificialintelligence", "#aiautomation", "#voiceassistant",
        "#aiinnovation", "#futureofwork",
    ],
    "hospitality": [
        "#hospitality", "#hospitalityindustry", "#guestexperience",
        "#hotelindustry", "#hospitalitytech", "#serviceexcellence",
        "#customerexperience", "#hospitalitylife",
    ],
    "customer-service": [
        "#customerservice", "#customersupport", "#customerexperience",
        "#cx", "#customersuccess", "#servicewithasmile",
        "#supportteam", "#customercare",
    ],
    "default": [
        "#rhythmiq", "#voiceai", "#hospitalitytech", "#customerexperience",
        "#restauranttech", "#aiforbusiness", "#smartservice",
    ],
}


def _detect_category(folder_name: str) -> str:
    folder = folder_name.lower()
    for key in CATEGORY_TAGS:
        if key in folder or key.replace("-", " ") in folder or key.replace("-", "") in folder:
            return key
    return "default"


def _filename_to_title(filename: str) -> str:
    """
    Convert e.g. 'voice-ai-checkin_demo.mp4' or 'CustomerServiceTip01.mp4'
    into a readable title like 'Voice Ai Checkin Demo' / 'Customer Service Tip 01'.
    """
    stem = filename.rsplit(".", 1)[0]
    # Strip a leading random ID prefix if present (e.g. "Bgn64wPLkD-")
    stem = re.sub(r"^[A-Za-z0-9]{10}-", "", stem)
    # Normalize separators to spaces
    stem = re.sub(r"[_\-]+", " ", stem)
    # Split CamelCase and digit boundaries
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"([A-Za-z])(\d)", r"\1 \2", stem)
    title = re.sub(r"\s+", " ", stem).strip().title()
    return title if title else stem


def generate_caption(filename: str, category_folder: str) -> str:
    """
    Returns a ready-to-post Instagram caption with title + hashtags + CTA.
    """
    title = _filename_to_title(filename)
    cat   = _detect_category(category_folder)
    tags  = CATEGORY_TAGS.get(cat, CATEGORY_TAGS["default"])

    caption = f"{title}\n\n{FOLLOW_CTA} 🎙️\n\n" + " ".join(tags)
    return caption


if __name__ == "__main__":
    # Quick test
    tests = [
        ("voice-ai-checkin-demo.mp4",        "voice-ai"),
        ("CustomerServiceTip01.mp4",         "customer-service"),
        ("restaurant_ordering_flow.mp4",     "restaurant"),
        ("front-desk-automation.mp4",        "hospitality"),
    ]
    for fname, folder in tests:
        print(f"File   : {fname}")
        print(f"Folder : {folder}")
        print(f"Caption:\n{generate_caption(fname, folder)}")
        print()
