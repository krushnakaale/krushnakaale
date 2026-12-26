"""Generate borderless two-column SVG showcases from live GitHub repository data."""
from html import escape
from textwrap import wrap


def _truncate(value, limit):
    value = str(value or '')
    return value if len(value) <= limit else value[:limit - 1].rstrip() + '…'


def _safe(value):
    return escape(str(value or ""), quote=True)


def render_projects(repositories, featured=False):
    repos = list(repositories)
    count = len(repos)
    rows = max(1, (count + 1) // 2)
    row_height = 166
    height = 16 + rows * row_height
    accent = "#A78BFA" if featured else "#22D3EE"
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{height}" viewBox="0 0 1100 {height}" role="img">',
        f'<title>{"Featured projects" if featured else "Latest repositories"} — live GitHub data</title>',
        '<rect width="1100" height="100%" fill="#0D1117"/>',
    ]
    if not repos:
        elements.append('<text x="20" y="70" fill="#9BAAB9" font-size="20">No public repositories yet</text>')
    for i, repo in enumerate(repos):
        x = 32 + (i % 2) * 550
        y = 20 + (i // 2) * row_height
        name = str(repo.get("name") or "Repository")
        language = str(repo.get("language") or "Other")
        description = str(repo.get("description") or "Explore source code and project details.")
        lines = wrap(description, width=49, break_long_words=True, break_on_hyphens=False)
        if len(lines) > 2:
            lines = [lines[0], _truncate(lines[1], 46)]
        stars = max(0, int(repo.get("stargazers_count") or 0))
        forks = max(0, int(repo.get("forks_count") or 0))
        pushed = str(repo.get("pushed_at") or "")[:10] or "N/A"
        elements.extend([
            f'<text x="{x}" y="{y+14}" font-size="13" font-family="monospace" fill="{accent}">{"// FEATURED" if featured else "// RECENT"}  ·  {_safe(_truncate(language, 22))}</text>',
            f'<text x="{x}" y="{y+49}" font-size="24" font-weight="700" font-family="Arial,sans-serif" fill="#39FF88">{_safe("› " + _truncate(name, 28))}</text>',
        ])
        for j, line in enumerate(lines[:2]):
            elements.append(f'<text x="{x}" y="{y+84+j*21}" font-size="16" font-family="Arial,sans-serif" fill="#C5D1DD">{_safe(line)}</text>')
        elements.append(f'<text x="{x}" y="{y+143}" font-size="14" font-family="monospace" fill="#9DB7AA">★ {stars}   ⑂ {forks}   ·   UPDATED {_safe(pushed)}</text>')
    elements.append('</svg>')
    return "\n".join(elements)


def render_latest_png(repositories, background_path, output_path, featured=False, light=False):
    """Render live repository rows over one centered photographic backdrop."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

    repos = list(repositories)
    if not featured:
        return render_repository_cards(repos, output_path, light=light)
    return render_featured_network(repos, output_path, light=light)
    width = 1100
    row_height = 166
    height = 16 + max(1, (len(repos) + 1) // 2) * row_height
    source = Image.open(background_path).convert("RGB")
    # One image across the entire section, never repeated per repository.
    background = ImageOps.fit(source, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    background.alpha_composite(Image.new("RGBA", (width, height), (3, 10, 13, 173 if featured else 65)))
    if not featured:
        # Transparent canvas with neutral black glass cards only.
        background = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        glass = Image.new("RGBA", background.size)
        surface = ImageDraw.Draw(glass)
        for i in range(len(repos)):
            x = 26 + (i % 2) * 550
            y = 17 + (i // 2) * row_height
            surface.rounded_rectangle((x,y,x+520,y+154), radius=14, outline=(39,255,150,95), width=3)
        background.alpha_composite(glass.filter(ImageFilter.GaussianBlur(7)))
        glass = Image.new("RGBA", background.size)
        surface = ImageDraw.Draw(glass)
        for i in range(len(repos)):
            x = 26 + (i % 2) * 550
            y = 17 + (i // 2) * row_height
            surface.rounded_rectangle((x,y,x+520,y+154), radius=14, fill=(35,42,40,155), outline=(100,180,145,125), width=1)
            surface.line((x+16,y+1,x+504,y+1), fill=(180,255,225,105), width=1)
        background.alpha_composite(glass)
        reflections = Image.new("RGBA", background.size)
        shine = ImageDraw.Draw(reflections)
        for i in range(len(repos)):
            x = 26 + (i % 2) * 550
            y = 17 + (i // 2) * row_height
            shine.polygon([(x+280,y+3),(x+505,y+3),(x+505,y+110),(x+410,y+110)], fill=(210,255,242,13))
        background.alpha_composite(reflections)
    draw = ImageDraw.Draw(background)
    if not featured:
        for i in range(len(repos)):
            x = 26 + (i % 2) * 550
            y = 17 + (i // 2) * row_height
            draw.line((x+18,y+5,x+155,y+5), fill="#7DEFC0", width=2)
    font_dir = "/usr/share/fonts/truetype/dejavu/"
    def font(size, bold=False):
        return ImageFont.truetype(font_dir + ("DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf"), size)

    def fit_text(value, max_width, selected_font):
        value = str(value or "")
        while value and draw.textbbox((0, 0), value, font=selected_font)[2] > max_width:
            value = value[:-1]
        return value

    for i, repo in enumerate(repos):
        x = 26 + (i % 2) * 550
        y = 17 + (i // 2) * row_height
        # Semi-transparent local reading surface retains the cinematic photo.
        if featured:
            draw.rounded_rectangle((x, y, x + 520, y + 154), radius=14, fill=(4, 16, 19, 172), outline=(23, 116, 88, 170), width=1)
        language = str(repo.get("language") or "Other")
        name = str(repo.get("name") or "Repository")
        description = str(repo.get("description") or "Explore source code and project details.")
        draw.text((x + 16, y + 12), ("// FEATURED  ·  " if featured else "// RECENT  ·  ") + fit_text(language, 245, font(13)), font=font(13), fill="#22D3EE")
        draw.text((x + 16, y + 38), "> " + fit_text(name, 448, font(22, True)), font=font(22, True), fill="#39FF88")
        words = description.split()
        lines = [""]
        for word in words:
            candidate = (lines[-1] + " " + word).strip()
            if draw.textbbox((0, 0), candidate, font=font(14))[2] <= 476:
                lines[-1] = candidate
            else:
                if len(lines) == 2:
                    break
                lines.append(word)
        for j, line in enumerate(lines[:2]):
            draw.text((x + 16, y + 78 + j * 19), line, font=font(14), fill="#D7E7E4")
        stars = max(0, int(repo.get("stargazers_count") or 0))
        forks = max(0, int(repo.get("forks_count") or 0))
        pushed = str(repo.get("pushed_at") or "")[:10] or "N/A"
        draw.text((x + 16, y + 131), f"STARS {stars}  |  FORKS {forks}  |  {pushed}", font=font(12), fill="#A8C9BB")
    (background.convert("RGB") if featured else background).save(output_path, format="PNG", optimize=True)


def render_repository_timeline(repos, output_path):
    from PIL import Image, ImageDraw, ImageFont
    width = 1100
    step = 156
    height = 108 + max(1, (len(repos)+1)//2) * step
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    def font(size, bold=False):
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)
    def fit(value, limit, size, bold=False):
        value = str(value or "")
        original = value
        while value and draw.textlength(value + ("…" if value != original else ""), font=font(size, bold)) > limit:
            value = value[:-1]
        return value + ("…" if value != original else "")
    def label(x, y, value, size=16, color="#BDBDBD", bold=False):
        draw.text((x,y), value, font=font(size,bold), fill=color)
    green = "#39FF88"
    draw.ellipse((24,22,34,32), fill=green)
    label(46,15,"REPOSITORY STREAM",20,green,True)
    label(950,20,"AUTO-SYNC",14,"#A0A0A0")
    colors = {"Python":"#3572A5","HTML":"#E34C26","JavaScript":"#F1E05A","TypeScript":"#3178C6","CSS":"#563D7C","Java":"#B07219","C++":"#F34B7D"}
    for i, repo in enumerate(repos):
        y = 55 + (i//2)*step
        x = (i%2)*550
        label(x+15,y+17,f"{i+1:02}",15,"#A0A0A0")
        draw.rounded_rectangle((x+48,y,x+51,y+140),radius=1,fill=green)
        draw.rectangle((x+72,y+31,x+98,y+48),outline=green,width=2)
        draw.line((x+72,y+31,x+72,y+26,x+83,y+26,x+88,y+31),fill=green,width=2)
        label(x+113,y+10,fit(repo.get("name") or "Repository",420,19,True),19,green,True)
        label(x+113,y+40,"PUBLIC REPOSITORY",12,"#A0A0A0")
        label(x+65,y+70,fit(repo.get("description") or "Explore source code and project details.",465,14),14)
        draw.line((x+65,y+100,x+530,y+100),fill="#292929",width=1)
        lang = str(repo.get("language") or "Other")
        draw.ellipse((x+65,y+115,x+75,y+125),fill=colors.get(lang,"#A0A0A0"))
        label(x+82,y+110,fit(lang,95,12),12)
        label(x+185,y+110,f"STARS {int(repo.get('stargazers_count') or 0)}",12)
        label(x+260,y+110,f"FORKS {int(repo.get('forks_count') or 0)}",12)
        label(x+335,y+110,"UPDATED "+str(repo.get("updated_at") or repo.get("pushed_at") or "N/A")[:10],12)
    if not repos:
        label(65,90,"No public repositories yet",20)
    label(24,height-32,"GITHUB API  //  LIVE REPOSITORY DATA",14,"#A0A0A0")
    image.save(output_path,format="PNG",optimize=True)


def render_featured_spotlight(repos, output_path):
    from PIL import Image, ImageDraw, ImageFont
    width = 1100
    step = 205
    height = 65 + max(1, (len(repos)+1)//2)*step
    image = Image.new("RGBA",(width,height),(0,0,0,0))
    draw = ImageDraw.Draw(image)
    def font(size,bold=False):
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf",size)
    def label(x,y,value,size=16,color="#BDBDBD",bold=False):
        draw.text((x,y),str(value),font=font(size,bold),fill=color)
    def fit(value,limit,size,bold=False):
        value=str(value or "")
        original=value
        while value and draw.textlength(value+("…" if value!=original else ""),font=font(size,bold))>limit:
            value=value[:-1]
        return value+("…" if value!=original else "")
    green="#39FF88"
    label(24,12,"PROJECT SPOTLIGHT",18,green,True)
    label(870,17,"FEATURED COLLECTION",13,"#A0A0A0")
    for i,repo in enumerate(repos):
        x=24+(i%2)*550
        y=55+(i//2)*step
        label(x,y,f"{i+1:02}",28,green,True)
        label(x+440,y+8,">_",21,green,True)
        draw.line((x,y+48,x+500,y+48),fill=green,width=2)
        label(x,y+58,"FEATURED PROJECT",12,"#A0A0A0")
        label(x,y+80,fit(repo.get("name") or "Repository",500,19,True),19,green,True)
        desc=str(repo.get("description") or "Explore source code and project details.")
        label(x,y+108,fit(desc,500,13),13)
        label(x,y+137,fit(repo.get("language") or "Other",200,12),12)
        label(x+250,y+137,f"STARS {int(repo.get('stargazers_count') or 0)}  |  FORKS {int(repo.get('forks_count') or 0)}",12)
        draw.line((x,y+160,x+500,y+160),fill="#303030",width=1)
        label(x,y+170,"EXPLORE PROJECT",12,green)
    if not repos:
        label(24,70,"No featured projects available")
    image.save(output_path,format="PNG",optimize=True)


def render_repository_cards(repos, output_path, light=False):
    """Transparent two-column cards with readable live repository metadata."""
    from PIL import Image, ImageDraw, ImageFont
    width, step = 1100, 182
    height = 70 + max(1, (len(repos) + 1) // 2) * step
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    palette = {"#39FF88":"#08783E", "#C5D1DD":"#334155", "#101B18":"#F1F8F3", "#28483A":"#BBCFC2", "#7FB7A0":"#426758", "#8CE4BC":"#176A46"}
    def ink(color):
        return palette.get(color, color) if light else color
    def font(size, bold=False):
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)
    def fit(value, limit, size, bold=False):
        value = str(value or "")
        original = value
        while value and draw.textlength(value + ("…" if value != original else ""), font=font(size, bold)) > limit:
            value = value[:-1]
        return value + ("…" if value != original else "")
    def label(x, y, value, size=16, color="#C5D1DD", bold=False):
        draw.text((x, y), str(value), font=font(size, bold), fill=ink(color))
    label(12, 10, "REPOSITORY STREAM", 22, "#39FF88", True)
    label(880, 15, "GITHUB API / SYNC", 14, "#39FF88")
    for i, repo in enumerate(repos):
        x, y = 12 + (i % 2) * 550, 48 + (i // 2) * step
        draw.rounded_rectangle((x, y, x + 526, y + 166), radius=13, fill=ink("#101B18"), outline=ink("#28483A"), width=1)
        draw.rounded_rectangle((x + 1, y + 15, x + 4, y + 151), radius=2, fill=ink("#39FF88"))
        label(x + 18, y + 12, f"{i+1:02} / PUBLIC", 12, "#7FB7A0")
        label(x + 18, y + 35, fit(repo.get("name"), 490, 22, True), 22, "#39FF88", True)
        desc = " ".join(str(repo.get("description") or "Explore source code and project details.").split())
        label(x + 18, y + 75, fit(desc, 490, 15), 15)
        draw.line((x + 18, y + 108, x + 508, y + 108), fill=ink("#28483A"))
        label(x + 18, y + 121, fit(repo.get("language") or "Other", 125, 13), 13, "#8CE4BC")
        label(x + 154, y + 121, f"STARS {int(repo.get('stargazers_count') or 0)}", 13)
        label(x + 249, y + 121, f"FORKS {int(repo.get('forks_count') or 0)}", 13)
        label(x + 350, y + 121, str(repo.get("pushed_at") or "N/A")[:10], 13)
    if not repos:
        label(20, 80, "No recent public repositories", 18)
    image.save(output_path, format="PNG", optimize=True)


def render_featured_network(repos, output_path, light=False):
    """Radial investigation board using live public repository metadata."""
    from PIL import Image, ImageDraw, ImageFont
    import math
    repos = list(repos)[:4]
    image = Image.new("RGBA", (1100, 620), (246, 251, 248, 255) if light else (8, 15, 11, 255))
    d = ImageDraw.Draw(image)
    palette = {"#39FF88":"#08783E", "#D4E5DA":"#293D32", "#111F17":"#E4EFE7", "#294936":"#ABC9B6", "#91B5A0":"#426758", "#65A86B":"#6AAB87", "#294D35":"#A9CCB5", "#10251A":"#E5F2E9", "#FFFFFF":"#193B2B", "#A5C9B2":"#426758", "#101D15":"#FFFFFF", "#3B7050":"#AAC8B5", "#8DC9A3":"#426758", "#B5D0BF":"#426758"}
    def ink(color):
        return palette.get(color, color) if light else color
    green = "#39FF88"
    def font(size, bold=False):
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)
    def label(x, y, value, size=18, color="#D4E5DA", bold=False):
        d.text((x, y), str(value), font=font(size, bold), fill=ink(color), anchor="mm")
    def fit(value, limit, size, bold=False):
        value = str(value or "")
        original = value
        while value and d.textlength(value + ("…" if value != original else ""), font=font(size, bold)) > limit:
            value = value[:-1]
        return value + ("…" if value != original else "")
    for x in range(0, 1100, 25):
        d.line((x, 0, x, 620), fill=ink("#111F17"))
    for y in range(0, 620, 25):
        d.line((0, y, 1100, y), fill=ink("#111F17"))
    d.rounded_rectangle((5, 5, 1094, 614), radius=20, outline=ink("#294936"), width=2)
    label(550, 35, "PROJECT INVESTIGATION BOARD", 23, green, True)
    label(550, 65, "FEATURED COLLECTION  /  GITHUB API", 14, "#91B5A0")
    positions = [(235, 166), (865, 166), (235, 455), (865, 455)]
    cx, cy = 550, 310
    for x, y in positions[:len(repos)]:
        distance = math.hypot(x-cx, y-cy)
        for start in range(0, int(distance), 18):
            end = min(start+10, distance)
            d.line((cx+(x-cx)*start/distance, cy+(y-cy)*start/distance, cx+(x-cx)*end/distance, cy+(y-cy)*end/distance), fill=ink("#65A86B"), width=2)
    d.ellipse((cx-116,cy-116,cx+116,cy+116), outline=ink("#294D35"), width=2)
    d.ellipse((cx-101,cy-101,cx+101,cy+101), fill=ink("#10251A"), outline=ink(green), width=3)
    label(cx,cy-45,"SUBJECT",16,green)
    label(cx,cy-12,"FEATURED",26,"#FFFFFF",True)
    label(cx,cy+20,"PROJECTS",26,"#FFFFFF",True)
    label(cx,cy+57,f"{len(repos):02} REPOSITORIES",14,"#A5C9B2")
    for i, (repo, (x,y)) in enumerate(zip(repos, positions)):
        d.rounded_rectangle((x-190,y-76,x+190,y+76),radius=14,fill=ink("#101D15"),outline=ink("#3B7050"),width=2)
        d.ellipse((x-7,y-83,x+7,y-69),fill=ink(green))
        label(x,y-51,f"EVIDENCE {i+1:02}",14,"#8DC9A3")
        label(x,y-18,fit(repo.get("name") or "Repository",350,22,True),22,"#FFFFFF",True)
        label(x,y+12,fit(repo.get("language") or "Other",350,16),16,green)
        d.line((x-166,y+31,x+166,y+31),fill=ink("#294936"))
        label(x,y+51,f"STARS {int(repo.get('stargazers_count') or 0)}   /   FORKS {int(repo.get('forks_count') or 0)}",14,"#B5D0BF")
    label(550,585,"PUBLIC REPOSITORIES  /  AUTOMATIC REFRESH",14,"#91B5A0")
    image.save(output_path, format="PNG", optimize=True)
