from config import IMAGE_DIR
from tanks import load_tanks

used = {img for t in load_tanks() for img in t["images"]}
unused = [f.name for f in sorted(IMAGE_DIR.iterdir())
          if f.is_file() and f.name not in used]

if unused:
    print(f"{len(unused)} unused image(s):")
    for name in unused:
        print("  ", name)
else:
    print("Every image in the folder belongs to a tank.")