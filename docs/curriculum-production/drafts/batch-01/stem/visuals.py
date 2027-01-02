"""Offline original programmatic figures. No image model or external asset."""
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape
ROOT = Path(__file__).parent
INK = "#182e2a"
BLUE = "#d9edf2"
GREEN = "#dce8d7"
GOLD = "#e9bd6e"
CREAM = "#fffaf0"
def rect(x,y,w,h,fill=CREAM,stroke=INK):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
def label(x,y,s,size=18,anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{INK}" font-family="system-ui,sans-serif" font-size="{size}" text-anchor="{anchor}">{escape(s)}</text>'
def line(x1,y1,x2,y2,arrow=False,stroke=INK,dash=""):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="2"'+(' marker-end="url(#head)"' if arrow else '')+(f' stroke-dasharray="{dash}"' if dash else '')+'/>'
def doc(name,w,h,title,desc,elements):
    out=(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-labelledby="t d">'
         f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>'
         f'<defs><marker id="head" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0 0 L7 3 L0 6 z" fill="{INK}"/></marker>'
         f'<pattern id="shade" width="7" height="7" patternUnits="userSpaceOnUse"><rect width="7" height="7" fill="{GOLD}"/><path d="M0 7 L7 0" stroke="{INK}" stroke-width="1"/></pattern></defs>'
         f'<rect width="{w}" height="{h}" fill="{CREAM}"/>' + ''.join(elements) + '</svg>\n')
    (ROOT/name).write_text(out)
    return out
def strip(a,b,y):
    assert 0<=a<=b and b>0
    width=240; x=30; span=Fraction(width,b)
    parts=[rect(x+float(span*i),y,float(span),38,"url(#shade)" if i<a else CREAM) for i in range(b)]
    return parts+[label(x+width/2,y+60,f"{a}/{b}",18,"middle")]
def fraction_models():
    # Equal whole extent and shaded endpoint = 150 exactly.
    return doc("fraction-models.svg",300,225,"Same share, different names","Two identical strips. Top one of two shaded; bottom two of four. Each ends at same horizontal point.",
        [label(15,25,"Same whole; same shaded length",15),*strip(1,2,40),*strip(2,4,130),line(150,33,150,178,False,INK,"4 4")])
def pos(a,b):
    assert b>0 and 0<=a<=b
    return Fraction(30)+Fraction(240*a,b)
def fraction_line():
    parts=[label(15,25,"One whole, two equal-part scales",15),line(30,95,270,95)]
    for i in range(4):
        x=float(pos(i,3));parts.extend([line(x,80,x,95),label(x,70,f"{i}/3",14,"middle")])
    for i in range(7):
        x=float(pos(i,6));parts.extend([line(x,95,x,109),label(x,128,f"{i}/6",13,"middle")])
    x=float(pos(2,3));parts+=[f'<circle cx="{x}" cy="95" r="6" fill="{GOLD}" stroke="{INK}" stroke-width="2"/>',label(x,160,"same point",15,"middle"),label(30,48,"0",14,"middle"),label(270,48,"1",14,"middle")]
    return doc("fraction-line.svg",300,175,"One shared number line","Thirds above, sixths below; two thirds and four sixths at the shared point.",parts)
LAYERS=("Exosphere","Thermosphere","Mesosphere","Stratosphere","Troposphere")
def layers():
    parts=[label(15,25,"Atmosphere: five major layers",18),label(15,48,"Order only — NOT TO SCALE",13)]
    for i,name in enumerate(LAYERS):
        y=70+i*55; parts.extend([rect(18,y,264,48,BLUE if i<4 else GREEN),label(28,y+29,name,19)])
    parts += [label(28,70+4*55+43,"Most weather occurs here",12),rect(18,355,264,32,GOLD),label(28,377,"Earth’s surface",17),label(18,411,"Boundaries vary; ionosphere overlaps.",13)]
    return doc("atmosphere-layers.svg",300,430,"Atmospheric layer ladder","From bottom: Earth, troposphere, stratosphere, mesosphere, thermosphere, exosphere. Major layers not drawn to scale. Ionosphere overlaps.",parts)
def cycle():
    # Upper conceptual air box, water paths solid; energy path dashed.
    parts=[label(15,25,"Water moves between two systems",15),
        rect(10,40,280,178,BLUE),label(20,63,"ATMOSPHERE",17),
        label(150,88,"2. Cooling: condensation",13,"middle"),
        rect(20,110,115,50),label(77.5,140,"Water vapor",15,"middle"),
        rect(165,110,115,50),label(222.5,130,"Cloud droplets",13,"middle"),label(222.5,147,"(ice may form)",11,"middle"),
        line(135,135,165,135,True),
        rect(10,330,280,76,GREEN),label(20,352,"HYDROSPHERE",17),label(150,391,"Surface liquid water",18,"middle"),
        line(77,330,77,265),line(77,232,77,160,True),
        label(77,246,"1. Evaporation",13,"middle"),label(77,260,"liquid to vapor",12,"middle"),
        line(222,160,222,232),line(222,265,222,330,True),
        label(222,246,"3. Possible",13,"middle"),label(222,260,"precipitation",13,"middle"),
        label(150,293,"Sun's energy",12,"middle"),line(150,300,150,330,True,INK,"5 4"),
        label(14,431,"Dashed: energy from sunlight",13),line(30,443,78,443,True,INK,"5 4"),label(88,448,"not a water path",13),
        label(14,475,"Solid arrows: water movement/change",12),label(14,493,"Conceptual; not distance or timing.",12)]
    return doc("atmosphere-water-cycle.svg",300,510,"Atmosphere and water system exchange","Water at the surface evaporates into air, vapor may condense to droplets and ice may form; water may return as precipitation. Sun supplies energy for evaporation; picture is conceptual.",parts)
def model(a,b,k):
    if not all(type(i) is int for i in (a,b,k)) or not (0<=a<=b<=12 and b>0 and 1<=k<=3 and b*k<=36):
        raise ValueError("bounds")
    return {"original":[a,b],"split":[a*k,b*k],"position":str(Fraction(a,b))}
def main():
    for f in (fraction_models,fraction_line,layers,cycle): f()
if __name__=="__main__":main()
