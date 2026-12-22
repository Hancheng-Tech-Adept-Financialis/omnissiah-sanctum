from pathlib import Path
from PIL import Image, ImageDraw, ImageOps, ImageFilter
root=Path(r"C:\Users\forse\Documents\deepseek-harness\default-workspace\Omnissiah_Sanctum")
src=Image.open(root/"assets"/"images"/"omnissiah.png").convert("RGB")
# Portrait crop centered on the face/gear halo, preserve square for app icon.
w,h=src.size
side=min(w,h)
left=(w-side)//2; top=int((h-side)*0.22)
sq=src.crop((left,top,left+side,top+side)).resize((256,256),Image.Resampling.LANCZOS)
mask=Image.new("L",(256,256),0); ImageDraw.Draw(mask).rounded_rectangle((2,2,253,253),radius=52,fill=255)
icon=Image.new("RGBA",(256,256),(11,10,10,255)); icon.paste(sq,(0,0),mask)
d=ImageDraw.Draw(icon); d.rounded_rectangle((3,3,252,252),radius=52,outline=(197,160,89,255),width=4)
icon.save(root/"assets"/"sanctum.ico",format="ICO",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
icon.save(root/"assets"/"sanctum_icon.png")
print("icon written",(root/"assets"/"sanctum.ico").stat().st_size,"bytes")
