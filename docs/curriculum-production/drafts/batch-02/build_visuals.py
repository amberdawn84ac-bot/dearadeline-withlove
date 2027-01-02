"""Deterministic field-journal teaching diagrams; no provider calls."""
from pathlib import Path
from html import escape

HERE = Path(__file__).resolve().parent
PAPER, INK, GREEN, GOLD, ROSE = "#fff8ee", "#173d34", "#d7e5d3", "#efd49a", "#e2bfc8"

def label(x, y, text, size=14, bold=False, anchor="start"):
    weight = "bold" if bold else "normal"
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{INK}">{escape(text)}</text>'

def rect(x,y,w,h,fill=GREEN):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>'

def wrap(title, desc, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 {h}" role="img" aria-labelledby="ttl desc">'
           f'<title id="ttl">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>'
           f'<rect width="320" height="{h}" rx="12" fill="{PAPER}"/><g font-family="system-ui,sans-serif">' + "".join(body) + "</g></svg>\n")

def health():
    body=[label(16,29,"Follow the evidence",20,True)]
    cards=[("Claim","What exactly is asserted?"),("Source","Who said it, and when?"),("Evidence","What original record exists?"),("Limits","What does it not show?"),("Next check","Find independent support.")]
    for i,(heading,detail) in enumerate(cards):
        y=45+86*i; body += [rect(16,y,288,68,GREEN if i%2==0 else GOLD),label(26,y+25,heading,17,True),label(26,y+48,detail)]
        if i<4: body += [f'<path d="M160 {y+68}v15m-5-5 5 5 5-5" fill="none" stroke="{INK}" stroke-width="2"/>']
    return wrap("Evidence trail", "Five sequential cards give claim, source, original evidence, limits, and independent next check.",490,body)

def scarcity():
    body=[label(16,28,"Six tools, nine requests",20,True),label(16,54,"Available tools: 6",15)]
    for i in range(9):
        x=18+31*i
        if i < 6: body.append(f'<rect x="{x}" y="66" width="25" height="25" rx="3" fill="{GREEN}" stroke="{INK}"/>')
        else: body.append(f'<rect x="{x}" y="66" width="25" height="25" rx="3" fill="none" stroke="{INK}" stroke-dasharray="4 3"/>')
    body.append(label(16,120,"Requested tools: 9",15))
    for i in range(9):
        body.append(f'<rect x="{18+31*i}" y="132" width="25" height="25" rx="3" fill="{GOLD}" stroke="{INK}"/>')
    body += [f'<path d="M204 166v10h87v-10" stroke="{INK}" stroke-width="2" fill="none"/>',label(247,196,"3 unfilled",14,True,"middle"),label(16,224,"9 requested − 6 available = 3",15,True), label(16,249,"Tools still exist; not all requests fit.",13)]
    return wrap("Scarcity model","Six shaded available token squares and three dashed missing slots align with nine requested squares; three requests unfilled.",266,body)

def homestead():
    body=[label(16,29,"Water moves material",20,True),
          label(16,55,"1. Liquid flow on a slope",15,True),
          '<path d="M24 78L280 143L280 168L24 108Z" fill="#cabb9b" stroke="#173d34"/>',
          '<path d="M30 75Q90 83 135 104T270 138" fill="none" stroke="#46788c" stroke-width="8"/>',
          '<path d="M239 129l30 10-17-19" fill="none" stroke="#46788c" stroke-width="3"/>',
          label(22,190,"Flow can carry grains downhill.",14),
          label(16,224,"2. Dissolved vs suspended",15,True),
          rect(16,240,138,108,"#e0eef0"),rect(166,240,138,108,"#e0eef0")]
    for i,(x,y) in enumerate([(35,276),(73,294),(104,268),(42,330),(115,313),(82,320)]):
        body.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{GOLD if i%2 else ROSE}" stroke="{INK}"/>')
        body.append(label(x,y+3,"+" if i%2 else "−",9,True,"middle"))
    for x,y,r in [(180,334,5),(194,328,5),(220,332,6),(240,337,5),(260,329,6),(288,335,5),(222,287,3)]:
        body.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#9b845d" stroke="{INK}"/>')
    body += [label(85,365,"Dissolved ions",13,True,"middle"),label(235,365,"Grains / settling",13,True,"middle"),label(16,386,"Schematic, not to scale.",12)]
    return wrap("Water and material","Illustration of water moving downhill over particles; separate cups show dispersed dissolved ions versus grains at the bottom. Not measured data or scale.",405,body)

def justice():
    data=[(2019,3.7),(2020,8.1),(2021,5.3),(2022,3.6),(2023,3.6),(2024,4.0)]
    body=[label(16,28,"Pattern is not a cause",20,True),label(16,51,"Annual U.S. unemployment rate",13)]
    # y axis 0–10%, exact linear scale; all labels are source data, not invented.
    x0,y0,width,height=42,235,250,150
    for tick in range(0,11,2):
        y=y0-tick*height/10
        body.extend([f'<path d="M{x0} {y}h{width}" stroke="#c9d0c6" stroke-width="1"/>',label(35,y+4,f"{tick}%",10,False,"end")])
    points=[]
    for i,(year,rate) in enumerate(data):
        x=x0+i*width/5;y=y0-rate*height/10;points.append((x,y))
        body += [label(x,y-8,f"{rate:.1f}",11,True,"middle"),label(x,y0+18,str(year),10,False,"middle")]
    body += [f'<polyline points="{" ".join(f"{x},{y}" for x,y in points)}" fill="none" stroke="{INK}" stroke-width="2"/>']
    for x,y in points: body.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{GOLD}" stroke="{INK}"/>')
    body += [label(16,274,"Source: CPS annual table 1 (BLS)",12),label(16,293,"Denominator: civilian labor force",12),rect(16,310,288,66,GREEN),label(26,335,"What is measured?",16,True),label(26,356,"A national survey estimate.",13),rect(16,387,288,66,GOLD),label(26,411,"What is not measured here?",16,True),label(26,433,"Individual causes or fault.",13)]
    return wrap("Reported national unemployment pattern","Chart 2019 3.7%, 2020 8.1%, 2021 5.3%, 2022 and 2023 3.6%, 2024 4.0%; these population estimates alone do not identify personal cause or fault.",470,body)

BUILDERS={"health-claims.svg":health,"government-scarcity.svg":scarcity,"homestead-water.svg":homestead,"justice-patterns.svg":justice}
if __name__=="__main__":
    for name, build in BUILDERS.items(): (HERE/name).write_text(build())
