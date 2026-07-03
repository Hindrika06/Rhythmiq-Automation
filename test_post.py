"""
Quick manual test — posts the next queued video from posts/pending/ immediately.
Skips any video that has already been posted. Run: python test_post.py
"""

import sys

sys.stdout.reconfigure(encoding="utf-8")

from instagram_poster import run

if __name__ == "__main__":
    run()
