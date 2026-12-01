"""Native editable PowerPoint themes for Tez Slayd."""
from __future__ import annotations
import re
from io import BytesIO
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt
from slide_structure import get_slide_structure

MAXIMALISM_PALETTES = [
 ("FFF0D6", "171717", "F42F68", "4B3BE5"),
 ("FFE84A", "171717", "F42F68", "171717"),
 ("4B3BE5", "FFFFFF", "FFE84A", "F42F68"),
 ("F42F68", "171717", "FFE84A", "4B3BE5"),
 ("171717", "FFFFFF", "FFE84A", "F42F68"),
]
MAXIMALISM_FONT = "Aptos Display"
THEMES = {
 "minimal":("Minimal Pop","FFF7E8","202020","F05A78","3454D1",MAXIMALISM_FONT),
 "professional":("Bold Business","F2F5FA","14233B","F08A24","2457A6",MAXIMALISM_FONT),
 "modern":("Neo Modern","EAF4FF","15243A","2678D8","53C7C8",MAXIMALISM_FONT),
 "corporate":("Corporate Pop","F4F2EA","1D2B36","E3A72F","356B73",MAXIMALISM_FONT),
 "gradient":("Color Burst","FFF0F5","281B3B","F04E98","6551D8",MAXIMALISM_FONT),
 "dark":("Night Contrast","171A2B","F8F4EA","C5F36B","E34F82",MAXIMALISM_FONT),
 "academic":("Academic Editorial","F7F0E5","252525","9C3D46","D9B96E",MAXIMALISM_FONT),
 "creative":("Creative Burst","FFF36B","171717","F02E68","5735D5",MAXIMALISM_FONT),
 "editorial":("Editorial Cut","F5F0E8","222222","D94738","A5A04B",MAXIMALISM_FONT),
 "swiss":("Swiss Grid","FFFFFF","111111","E53935","275DAD",MAXIMALISM_FONT),
 "glass":("Glass Layers","E7F6F7","17323B","18A6A6","6557C8",MAXIMALISM_FONT),
 "nature":("Eco Forms","EDF4E5","203B2C","D87938","6C9B58",MAXIMALISM_FONT),
 "luxury":("Luxury Signal","211B1B","F5E9CC","C8A75B","7A3346",MAXIMALISM_FONT),
 "tech":("Tech Matrix","111D32","F1F7FF","36D6E7","7259E8",MAXIMALISM_FONT),
 "warm":("Warm Geometry","FCE8D8","3A2721","E46D42","8B5BC7",MAXIMALISM_FONT),
}

def _rgb(value):
 return RGBColor.from_string(value)

def _text(slide,text,x,y,w,h,size,color,font,bold=False,align=PP_ALIGN.LEFT):
 shape=slide.shapes.add_textbox(x,y,w,h)
 frame=shape.text_frame
 frame.clear()
 frame.word_wrap=True
 # Let PowerPoint shrink text inside its existing box instead of clipping long
 # Uzbek titles, paragraphs, or reference lists beyond the slide boundary.
 frame.auto_size=MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
 frame.vertical_anchor=MSO_ANCHOR.MIDDLE
 frame.margin_left=Inches(.08)
 frame.margin_right=Inches(.08)
 frame.margin_top=Inches(.04)
 frame.margin_bottom=Inches(.04)
 p=frame.paragraphs[0]
 p.alignment=align
 run=p.add_run()
 run.text=text
 run.font.name=font
 run.font.size=Pt(size)
 run.font.bold=bold
 run.font.color.rgb=_rgb(color)
 return shape

def _marker(slide,key,x,y,w,h,size,color,font,bold=False):
 return _text(slide,"{{"+key+"}}",x,y,w,h,size,color,font,bold)

def _slide_palette(number, theme):
 # Each design keeps the Maximalism layout but has its own distinct color system.
 details = THEMES.get(theme)
 if details is None:
  raise ValueError(f"Noma’lum dizayn: {theme}")
 return details[1:5]


def _decorate(slide, number, bg, fg, accent, panel):
 # Maximalist editorial collage: bold blocks, overlapping geometry and high contrast.
 slide.background.fill.solid()
 slide.background.fill.fore_color.rgb = _rgb(bg)
 shapes = [
  (MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(.22), Inches(7.5), accent, 0),
  (MSO_SHAPE.PARALLELOGRAM, Inches(9.85), Inches(-.52), Inches(3.9), Inches(2.35), panel, -12),
  (MSO_SHAPE.OVAL, Inches(10.75), Inches(4.85), Inches(2.7), Inches(2.7), accent, 0),
  (MSO_SHAPE.RECTANGLE, Inches(.25), Inches(6.72), Inches(3.2), Inches(.48), panel, -7),
  (MSO_SHAPE.OVAL, Inches(8.85), Inches(5.2), Inches(1.05), Inches(1.05), fg, 0),
 ]
 for kind, x, y, w, h, color, rotation in shapes:
  shape = slide.shapes.add_shape(kind, x, y, w, h)
  shape.fill.solid()
  shape.fill.fore_color.rgb = _rgb(color)
  shape.line.color.rgb = _rgb(fg)
  shape.line.width = Pt(1.5)
  shape.rotation = rotation
 # Small editorial label in a contrasting sticker block.
 sticker = slide.shapes.add_shape(
  MSO_SHAPE.RECTANGLE, Inches(.72), Inches(.48), Inches(2.25), Inches(.34)
 )
 sticker.fill.solid()
 sticker.fill.fore_color.rgb = _rgb(fg)
 sticker.line.fill.background()
 tf = sticker.text_frame
 tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
 tf.word_wrap = True
 tf.text = "TEZ SLAYD  /  MAXIMALISM"
 tf.margin_left = Inches(.08)
 tf.margin_right = Inches(.04)
 tf.margin_top = 0
 tf.margin_bottom = 0
 run = tf.paragraphs[0].runs[0]
 run.font.name = MAXIMALISM_FONT
 run.font.size = Pt(7)
 run.font.bold = True
 run.font.color.rgb = _rgb(bg)

def _content(slide,n,count,fg,accent,font):
 if n==1:
  _marker(slide,"MAVZU", Inches(.9), Inches(1.7), Inches(11.5), Inches(2),34,fg,font,True)
  _marker(slide,"ISM_FAMILYA", Inches(.95), Inches(4.15), Inches(6.5), Inches(.45),17,accent,font)
  _marker(slide,"GURUH", Inches(.95), Inches(4.65), Inches(6.5), Inches(.4),14,fg,font)
 elif n==2:
  _text(slide,"TAQDIMOT REJASI", Inches(.9), Inches(.85), Inches(10.8), Inches(.7),28,accent,font,True)
  for i in range(1,6):
   _marker(slide,f"REJA_{i}", Inches(1.1), Inches(1.65+(i-1)*.9), Inches(10.7), Inches(.62),19,fg,font)
 elif n==3:
  _text(slide,"KIRISH", Inches(.9), Inches(.85), Inches(10.8), Inches(.7),28,accent,font,True)
  _marker(slide,"KIRISH_MATNI", Inches(.95), Inches(1.85), Inches(11.1), Inches(3.9),22,fg,font)
 elif n==count-2:
  _text(slide,"XULOSA", Inches(.9), Inches(.85), Inches(10.8), Inches(.7),28,accent,font,True)
  _marker(slide,"XULOSA", Inches(.95), Inches(1.85), Inches(11.1), Inches(3.9),22,fg,font)
 elif n==count-1:
  _text(slide,"FOYDALANILGAN ADABIYOTLAR", Inches(.9), Inches(.8), Inches(11), Inches(.75),25,accent,font,True)
  _marker(slide,"ADABIYOTLAR", Inches(1), Inches(1.75), Inches(10.8), Inches(4.3),17,fg,font)
 elif n==count:
  _text(slide,"E’tiboringiz uchun rahmat", Inches(.85), Inches(2.35), Inches(11.7), Inches(1.45),38,fg,font,True,PP_ALIGN.CENTER)
 else:
  body_index=n-3
  structure=get_slide_structure(count)
  mapping=[
   (plan, "" if part==1 else f"_{part}")
   for plan, part_count in enumerate(structure["plan_parts"],1)
   for part in range(1,part_count+1)
  ]
  plan,part=mapping[body_index-1]
  _marker(slide,f"REJA_{plan}_SARLAVHA", Inches(.9), Inches(.85), Inches(11), Inches(.9),27,accent,font,True)
  _marker(slide,f"REJA_{plan}_MATN{part}", Inches(.95), Inches(2), Inches(6.05), Inches(3.95),19,fg,font)

def build_theme_template(theme,slide_count):
 if theme not in THEMES:
  raise ValueError(f"Noma’lum dizayn: {theme}")
 get_slide_structure(slide_count)
 font = MAXIMALISM_FONT
 prs=Presentation()
 prs.slide_width=Inches(13.333)
 prs.slide_height=Inches(7.5)
 blank=prs.slide_layouts[6]
 for n in range(1,slide_count+1):
  slide=prs.slides.add_slide(blank)
  bg,fg,accent,panel = _slide_palette(n, theme)
  _decorate(slide,n,bg,fg,accent,panel)
  _content(slide,n,slide_count,fg,accent,font)
  if n not in (1,slide_count):
   _text(slide,f"TEZ SLAYD  ·  {n:02d}", Inches(10.7), Inches(6.93), Inches(1.9), Inches(.22),8,accent,font,True,PP_ALIGN.RIGHT)
 out=BytesIO()
 prs.save(out)
 return out.getvalue()


def _visual_phrases(text):
 """Extract three short, topic-grounded phrases without inventing facts."""
 text = re.sub(r"\s+", " ", str(text or "")).strip()
 parts = [item.strip(" •–—:;,.") for item in re.split(r"(?<=[.!?])\s+|[;•]", text) if item.strip()]
 if len(parts) < 3:
  words = text.split()
  if words:
   chunk = max(3, (len(words) + 2) // 3)
   parts = [" ".join(words[index:index + chunk]) for index in range(0, len(words), chunk)]
 return [re.sub(r"\s+", " ", item)[:76] for item in parts[:3] if item]


def _draw_visual_panel(slide, text, theme, fg, accent, panel, font,
                       allow_chart=True, allow_comparison=True, allow_process=True):
 """Add editable vector infographic or a chart only when real numeric data exists."""
 from pptx.enum.text import PP_ALIGN

 x, y, width, height = Inches(7.25), Inches(1.85), Inches(5.25), Inches(4.65)
 background = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, width, height)
 background.fill.solid()
 background.fill.fore_color.rgb = _rgb(panel)
 background.line.color.rgb = _rgb(panel)

 title = slide.shapes.add_textbox(Inches(7.62), Inches(2.08), Inches(4.55), Inches(.38))
 title.text_frame.word_wrap = True
 p = title.text_frame.paragraphs[0]
 p.alignment = PP_ALIGN.LEFT
 run = p.add_run()
 run.text = "MAVZUNING VIZUAL TAHLILI"
 run.font.name = font
 run.font.size = Pt(10)
 run.font.bold = True
 run.font.color.rgb = _rgb(accent)

 # A chart is created only when the text itself supplies multiple values in
 # the same unit. Dates, years and unrelated numbers are deliberately ignored.
 pattern = re.compile(
  r"(?<![\w])(?P<value>\d{1,4}(?:[.,]\d+)?)\s*(?P<unit>%|foiz|ta|mln|million|milliard|km|kg|tonna|soat)(?=$|[^\w])",
  re.IGNORECASE,
 )
 metrics = []
 for match in pattern.finditer(str(text or "")):
  unit = match.group("unit").casefold()
  value = float(match.group("value").replace(",", "."))
  if value <= 0:
   continue
  before = str(text)[:match.start()]
  label = re.split(r"[.!?;,:]\s*", before)[-1].strip()
  label = " ".join(label.split()[-4:]) or f"Ko‘rsatkich {len(metrics) + 1}"
  metrics.append((label[:28], value, unit))
  if len(metrics) >= 4:
   break

 same_unit = len(metrics) >= 2 and len({item[2] for item in metrics}) == 1
 if same_unit and allow_chart:
  maximum = max(item[1] for item in metrics)
  for index, (label, value, unit) in enumerate(metrics):
   row_y = Inches(2.85 + index * .78)
   _text(slide, label, Inches(7.62), row_y, Inches(1.65), Inches(.34), 9, fg, font, True)
   track = slide.shapes.add_shape(
    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.34), row_y + Inches(.07),
    Inches(2.2), Inches(.18)
   )
   track.fill.solid()
   track.fill.fore_color.rgb = _rgb("DCE3EC" if theme not in {"dark", "gradient", "luxury", "tech"} else "354356")
   track.line.fill.background()
   bar = slide.shapes.add_shape(
    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.34), row_y + Inches(.07),
    Inches(max(.12, 2.2 * value / maximum)), Inches(.18)
   )
   bar.fill.solid()
   bar.fill.fore_color.rgb = _rgb(accent)
   bar.line.fill.background()
   _text(slide, f"{value:g} {unit}", Inches(11.62), row_y, Inches(.72), Inches(.34), 8, fg, font, True)
  _text(slide, "Faqat matnda keltirilgan bir xil birlikdagi qiymatlar", Inches(7.62), Inches(5.95), Inches(4.5), Inches(.25), 7, fg, font)
  return "chart"

 phrases = _visual_phrases(text)
 if not phrases:
  return "empty"
 # Topic-specific diagrams use only the generated slide's own phrases.
 topic = str(text or "").casefold()
 if allow_comparison and any(word in topic for word in ("taqqos", "farq", "afzallik", "kamchilik")):
  labels = phrases[:2]
  table_shape = slide.shapes.add_table(
   2, 2, Inches(7.62), Inches(3.0), Inches(4.55), Inches(2.2)
  )
  table = table_shape.table
  table.columns[0].width = Inches(2.275)
  table.columns[1].width = Inches(2.275)
  values = (("1-YONDASHUV", "2-YONDASHUV"), (labels[0], labels[1]))
  for row_index, row in enumerate(table.rows):
   for col_index, cell in enumerate(row.cells):
    cell.text = values[row_index][col_index]
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(.12)
    cell.margin_right = Inches(.12)
    cell.margin_top = Inches(.08)
    cell.margin_bottom = Inches(.08)
    cell.fill.solid()
    cell.fill.fore_color.rgb = _rgb(
     accent if row_index == 0 else
     ("FFFFFF" if theme not in {"dark", "gradient", "luxury", "tech"} else "263445")
    )
    for paragraph in cell.text_frame.paragraphs:
     paragraph.alignment = PP_ALIGN.CENTER if row_index == 0 else PP_ALIGN.LEFT
     for run in paragraph.runs:
      run.font.name = font
      run.font.size = Pt(10 if row_index == 0 else 9)
      run.font.bold = row_index == 0
      run.font.color.rgb = _rgb("FFFFFF" if row_index == 0 else fg)
  _text(slide, "Mavzu bo‘yicha taqqoslash jadvali", Inches(7.62), Inches(5.45), Inches(4.4), Inches(.35), 11, accent, font, True)
  return "comparison"

 if not allow_process:
  for index, label in enumerate(phrases):
   card_y = Inches(2.78 + index * 1.05)
   card = slide.shapes.add_shape(
    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.62), card_y, Inches(4.55), Inches(.62)
   )
   card.fill.solid()
   card.fill.fore_color.rgb = _rgb("FFFFFF" if theme not in {"dark", "gradient", "luxury", "tech"} else "263445")
   card.line.color.rgb = _rgb(accent)
   _text(slide, label, Inches(7.82), card_y + Inches(.07), Inches(4.15), Inches(.46), 10, fg, font, True)
  return "focus"

 # Default: three connected steps, rendered as editable PowerPoint shapes.
 for index, label in enumerate(phrases):
  card_y = Inches(2.78 + index * 1.05)
  node = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(7.66), card_y, Inches(.48), Inches(.48))
  node.fill.solid()
  node.fill.fore_color.rgb = _rgb(accent)
  node.line.fill.background()
  _text(slide, str(index + 1), Inches(7.66), card_y + Inches(.02), Inches(.48), Inches(.38), 11, "FFFFFF", font, True, PP_ALIGN.CENTER)
  card = slide.shapes.add_shape(
   MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.35), card_y - Inches(.03), Inches(3.78), Inches(.62)
  )
  card.fill.solid()
  card.fill.fore_color.rgb = _rgb("FFFFFF" if theme not in {"dark", "gradient", "luxury", "tech"} else "263445")
  card.line.color.rgb = _rgb(accent)
  _text(slide, label, Inches(8.52), card_y + Inches(.02), Inches(3.42), Inches(.48), 10, fg, font, True)
  if index < len(phrases) - 1:
   connector = slide.shapes.add_shape(
    MSO_SHAPE.RECTANGLE, Inches(7.87), card_y + Inches(.48), Inches(.05), Inches(.55)
   )
   connector.fill.solid()
   connector.fill.fore_color.rgb = _rgb(accent)
   connector.line.fill.background()
 return "process"


def apply_topic_visuals(presentation, replacements, theme, slide_count, layout_plan=None):
 """Add editable topic visuals only inside regions reserved by the layout plan."""
 if theme not in THEMES:
  return {"added": 0, "charts": 0, "diagrams": 0}
 font = MAXIMALISM_FONT
 structure = get_slide_structure(slide_count)
 mapping = [
  (plan, "" if part == 1 else f"_{part}")
  for plan, part_count in enumerate(structure["plan_parts"], 1)
  for part in range(1, part_count + 1)
 ]
 stats = {"added": 0, "charts": 0, "diagrams": 0}
 planned = {}
 if isinstance(layout_plan, dict):
  planned = {
   item.get("output_slide"): item
   for item in layout_plan.get("plans", [])
   if isinstance(item, dict) and isinstance(item.get("output_slide"), int)
  }
 for slide_number, (plan, part) in enumerate(mapping, 4):
  if slide_number > len(presentation.slides) - 3:
   break
  selected_archetype = None
  if isinstance(layout_plan, dict):
   slide_plan = planned.get(slide_number, {})
   selected_archetype = slide_plan.get("selected_archetype") if isinstance(slide_plan, dict) else None
   regions = slide_plan.get("target_regions", {}) if isinstance(slide_plan, dict) else {}
   if not isinstance(regions, dict) or not regions.get("visuals"):
    continue
   # Keep the drawing code inside the geometry declared by the built-in adapter.
   region = regions["visuals"][0]
   expected_region = (7.25, 1.85, 5.25, 4.65)
   actual_region = tuple(round(float(region.get(key, 0)), 2) for key in ("x", "y", "width", "height"))
   if actual_region != expected_region:
    continue
  key = f"REJA_{plan}_MATN{part}"
  _bg, fg, accent, panel = _slide_palette(slide_number, theme)
  visual_type = _draw_visual_panel(
   presentation.slides[slide_number - 1], replacements.get(key, ""),
   theme, fg, accent, panel, font,
   allow_chart=(selected_archetype == "chart") if isinstance(layout_plan, dict) else True,
   allow_comparison=(selected_archetype == "comparison") if isinstance(layout_plan, dict) else True,
   allow_process=(selected_archetype in {"process", "timeline"}) if isinstance(layout_plan, dict) else True,
  )
  if visual_type != "empty":
   stats["added"] += 1
   stats["charts" if visual_type == "chart" else "diagrams"] += 1
 return stats
