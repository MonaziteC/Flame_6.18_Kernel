from PIL import Image, ImageFont, ImageDraw
font=ImageFont.truetype("DejaVuSans.ttf",46)
with open("probe/glyphs.h","w") as out:
    print("static const unsigned char glyphs[95][3329]={", file=out)
    for c in map(chr,range(32,127)):
        im=Image.new("L",(52,64))
        ImageDraw.Draw(im).text((0,4),c,fill=255,font=font)
        print("{"+str(round(font.getlength(c)))+","+','.join(map(str,im.tobytes()))+"},",file=out)
    print("};",file=out)
