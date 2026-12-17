import JSZip from 'jszip'
import type {Book, Plan, Brief} from './Studio'

const xml=(s:string)=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const bytes=(s:string)=>new TextEncoder().encode(s)
const jpg=(s:string)=>Uint8Array.from(atob(s.split(',')[1]),c=>c.charCodeAt(0))

export async function epub(book:Book,b:Brief,p:Plan){
 const zip=new JSZip()
 zip.file('mimetype','application/epub+zip',{compression:'STORE'})
 zip.file('META-INF/container.xml','<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
 let manifest='',spine='',links=''
 function page(id:string,title:string,content:string,src?:string){
   if(src){
     zip.file(id+'.jpg',jpg(src))
     manifest+='<item id="pic'+id+'" href="'+id+'.jpg" media-type="image/jpeg" '+(id==='front'?'properties="cover-image"':'')+'/>'
   }
   const doc='<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en"><head><title>'+xml(title)+'</title></head><body><h1>'+xml(title)+'</h1>'
   zip.file(id+'.xhtml',doc+(src?'<img style="max-width:100%" alt="" src="'+id+'.jpg"/>':'')+content+'</body></html>')
   manifest+='<item id="'+id+'" href="'+id+'.xhtml" media-type="application/xhtml+xml" '+(id==='toc'?'properties="nav"':'')+'/>'
   spine+='<itemref idref="'+id+'"/>'
   links+='<li><a href="'+id+'.xhtml">'+xml(title)+'</a></li>'
 }
 const prose=(s:string)=>s.split(/\n+/).map(line=>'<p>'+xml(line)+'</p>').join('')
 page('front',p.title,prose([book.author,b.credit,p.blurb,book.title,book.sourceUrl,b.mode].join('\n')),p.cover)
 p.parts.forEach((part,i)=>page('part'+i,part.heading,prose(part.text!),part.image))
 page('toc','Contents','<nav epub:type="toc"><ol>'+links+'</ol></nav>')
 zip.file('book.opf','<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:'+crypto.randomUUID()+'</dc:identifier><dc:title>'+xml(p.title)+'</dc:title><dc:creator>'+xml(book.author)+'</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">'+new Date().toISOString().slice(0,19)+'Z</meta></metadata><manifest>'+manifest+'</manifest><spine>'+spine+'</spine></package>')
 return zip.generateAsync({type:'blob',mimeType:'application/epub+zip'})
}

// Each page is a single 300 dpi JPEG. Offsets must count bytes, including binary streams.
function pdf(width:number,height:number){
 const data:BlobPart[]=[],offsets:number[]=[0]
 let size=0,count=0,kids=''
 function push(value:string|Uint8Array){
   const raw=typeof value==='string'?bytes(value):value
   data.push(new Uint8Array(raw));size+=raw.length
 }
 function obj(n:number,s:string){offsets[n]=size;push(n+' 0 obj\n'+s+'\nendobj\n')}
 push('%PDF-1.4\n%âãÏÓ\n')
 obj(1,'<< /Type /Catalog /Pages 2 0 R >>')
 return {
   add(canvas:HTMLCanvasElement){
     const id=3+3*count++,img=jpg(canvas.toDataURL('image/jpeg',.96))
     kids+=id+' 0 R '
     const stream='q '+width*72+' 0 0 '+height*72+' 0 0 cm /I Do Q\n'
     obj(id,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+width*72+' '+height*72+'] /Resources << /XObject << /I '+(id+2)+' 0 R >> >> /Contents '+(id+1)+' 0 R >>')
     obj(id+1,'<< /Length '+stream.length+' >>\nstream\n'+stream+'endstream')
     offsets[id+2]=size
     push((id+2)+' 0 obj\n<< /Type /XObject /Subtype /Image /Width '+canvas.width+' /Height '+canvas.height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+img.length+' >>\nstream\n')
     push(img);push('\nendstream\nendobj\n')
   },
   finish(){
     obj(2,'<< /Type /Pages /Kids ['+kids+'] /Count '+count+' >>')
     const at=size
     push('xref\n0 '+offsets.length+'\n0000000000 65535 f \n')
     for(const offset of offsets.slice(1))push(String(offset).padStart(10,'0')+' 00000 n \n')
     push('trailer\n<< /Size '+offsets.length+' /Root 1 0 R >>\nstartxref\n'+at+'\n%%EOF\n')
     return new Blob(data,{type:'application/pdf'})
   }
 }
}

export async function printFiles(book:Book,b:Brief,p:Plan,stock:number){
 const [w,h]=b.trim.split(' ').map(parseFloat)
 const sheet=document.createElement('canvas'),ctx=sheet.getContext('2d')!
 const interior=pdf(w,h)
 let n=0,y=0
 const margin=.8,line=.24,limit=h-margin
 function fresh(width=w,height=h,color='white'){
   sheet.width=Math.round(width*300);sheet.height=Math.round(height*300)
   ctx.scale(300,300);ctx.fillStyle=color;ctx.fillRect(0,0,width,height)
   ctx.fillStyle='#182b21';ctx.textBaseline='top';y=margin
 }
 function end(){
   n++;ctx.font='.14px Georgia,serif';ctx.fillText(String(n),w/2,h-.48)
   interior.add(sheet);fresh()
 }
 function lines(s:string,width:number,font:number){
   ctx.font=font+'px Georgia,serif'
   const out:string[]=[]
   for(const para of s.split('\n')){
     let row=''
     for(const word of para.trim().split(/\s+/)){
       const next=row?row+' '+word:word
       if(ctx.measureText(next).width>width&&row){out.push(row);row=''}
       row=row?row+' '+word:word
       if(ctx.measureText(row).width>width)throw Error('Word too wide for trim. Edit '+word.slice(0,30))
     }
     out.push(row)
   }
   return out
 }
 function write(s:string,font=.17,leading=line){
   for(const row of lines(s,w-2*margin,font)){
     if(y+leading>limit)end()
     ctx.font=font+'px Georgia,serif';ctx.fillText(row,margin,y);y+=leading
   }
   y+=.12
 }
 async function paint(src:string,x:number,top:number,span:number){
   const img=new Image();img.src=src;await img.decode()
   const d=Math.min(span,img.naturalWidth/300,img.naturalHeight/300)
   ctx.drawImage(img,x+(span-d)/2,top,d,d)
   return d
 }
 fresh();write(p.title,.31,.43);write(book.author);write(b.credit);end()
 write('About this edition',.24,.34);write(p.blurb);write(book.title+' · '+book.author);write(book.sourceUrl,.13);write(b.mode);end()
 for(const a of p.parts){
   write(a.heading,.24,.34)
   if(a.image){
     if(y+3.6>limit)end()
     y+=await paint(a.image,margin,y,w-2*margin)+.15
   }
   write(a.text!);end()
 }
 if(n%2){interior.add(sheet);n++}
 const spine=n*stock,width=2*w+spine+.25
 const cover=pdf(width,h+.25)
 fresh(width,h+.25,'#f9f3e6')
 const front=w+spine+.125
 function block(s:string,x:number,top:number,font:number,max:number){
   const rows=lines(s,w-1,font)
   if(top+rows.length*font*1.4>max)throw Error('Shorten cover title, credit or blurb to fit.')
   for(const row of rows){ctx.fillText(row,x+.5,top);top+=font*1.4}
   return top
 }
 block(p.blurb,.125,.85,.17,h-1.65)
 let top=block(p.title,front,.66,.29,h-1.5)+.18
 if(p.cover)top+=await paint(p.cover,front+.5,top,Math.min(w-1,h-top-1.55))+.14
 block(book.author+'\n'+b.credit,front,top,.17,h-.35)
 cover.add(sheet)
 const zip=new JSZip()
 zip.file('interior.pdf',interior.finish());zip.file('wrap.pdf',cover.finish())
 zip.file('proof.txt',[n+' pages, '+w+' × '+h+' in, no interior bleed','Cover '+width+' × '+(h+.25)+' in, 0.125 in bleed, spine '+spine+' in','300 dpi raster pages. Compare with your printer template and inspect a physical proof before release.'].join('\n'))
 return zip.generateAsync({type:'blob'})
}
