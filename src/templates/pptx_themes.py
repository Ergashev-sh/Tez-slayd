"""Native editable PowerPoint themes for Tez Slayd."""
from __future__ import annotations
from io import BytesIO
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

THEMES = {
 "minimal":("Minimal","FFFFFF","111827","111827","F3F4F6","Aptos"),
 "professional":("Professional","F7F9FC","182B49","3478DB","EAF1FB","Aptos"),
 "modern":("Modern","F5F7FF","10152D","6658E8","E8E6FF","Aptos Display"),
 "corporate":("Corporate","FFFFFF","102A43","087E8B","E8F4F4","Aptos"),
 "gradient":("Gradient","171B43","FFFFFF","FFCF70","30356B","Aptos Display"),
 "dark":("Dark","101318","F5F7FA","69A7FF","202631","Aptos"),
 "academic":("Academic","FBFAF6","242B36","245B83","EDF1F3","Georgia"),
 "creative":("Creative","FFF5EC","3A2142","F05A42","FFE1D4","Aptos Display"),
 "editorial":("Editorial","F8F6F1","191919","B34132","EEE9DF","Georgia"),
 "swiss":("Swiss Grid","FFFFFF","101010","E32D2D","F1F1F1","Arial"),
 "glass":("Glass","E8EDFA","202B45","526DE5","FFFFFF","Aptos"),
 "nature":("Nature","F1F5EB","20382D","3E7957","E0EADC","Georgia"),
 "luxury":("Luxury","151515","F3E8CF","C8A96B","29251E","Georgia"),
 "tech":("Tech","071523","E4F5FF","00C2FF","10283A","Aptos"),
 "warm":("Warm","FBF0DF","422F27","B85C38","F2DFC7","Georgia"),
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

def _decorate(slide,theme,accent,panel):
 if theme in {"corporate","tech"}:
  shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0, Inches(.16), Inches(7.5))
 elif theme in {"professional","editorial","swiss"}:
  shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(.65), Inches(.55), Inches(12), Inches(.045))
 elif theme in {"gradient","glass","creative"}:
  shape=slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.5), Inches(-1.2), Inches(4.2), Inches(4.2))
 elif theme in {"luxury","academic","nature","warm","minimal"}:
  shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(.72), Inches(6.92), Inches(11.85), Inches(.035))
 elif theme=="dark":
  shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.9), Inches(.55), Inches(1.65), Inches(.42))
 else:
  return
 shape.fill.solid()
 shape.fill.fore_color.rgb=_rgb(accent if theme not in {"gradient","glass","creative","dark"} else panel)
 shape.line.fill.background()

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
  if count==10: mapping=[(1,""),(2,""),(3,""),(3,"_2")]
  elif count==15: mapping=[(p,s) for p in range(1,5) for s in ("","_2")]+[(5,"")]
  else: mapping=[(p,s) for p in range(1,5) for s in ("","_2","_3")]+[(5,""),(5,"_2")]
  plan,part=mapping[body_index-1]
  _marker(slide,f"REJA_{plan}_SARLAVHA", Inches(.9), Inches(.85), Inches(11), Inches(.9),27,accent,font,True)
  _marker(slide,f"REJA_{plan}_MATN{part}", Inches(.95), Inches(2), Inches(11.1), Inches(3.8),21,fg,font)

def build_theme_template(theme,slide_count):
 if theme not in THEMES:
  raise ValueError(f"Noma’lum dizayn: {theme}")
 if isinstance(slide_count,bool) or slide_count not in (10,15,20):
  raise ValueError("Faqat 10, 15 yoki 20 slaydli format qo‘llab-quvvatlanadi.")
 _,bg,fg,accent,panel,font=THEMES[theme]
 prs=Presentation()
 prs.slide_width=Inches(13.333)
 prs.slide_height=Inches(7.5)
 blank=prs.slide_layouts[6]
 for n in range(1,slide_count+1):
  slide=prs.slides.add_slide(blank)
  slide.background.fill.solid()
  slide.background.fill.fore_color.rgb=_rgb(bg)
  _decorate(slide,theme,accent,panel)
  _content(slide,n,slide_count,fg,accent,font)
  if n not in (1,slide_count):
   _text(slide,f"TEZ SLAYD  ·  {n:02d}", Inches(10.7), Inches(6.93), Inches(1.9), Inches(.22),8,accent,font,True,PP_ALIGN.RIGHT)
 out=BytesIO()
 prs.save(out)
 return out.getvalue()
