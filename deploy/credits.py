"""Read the original locally. Only allow-listed rights fields leave the archive."""
import json,re,sys,struct,os,tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from PIL import Image, IptcImagePlugin

def clean(value,n=300):
    if isinstance(value,bytes):
        value=value.decode('utf8','replace')
    return ' '.join(''.join(c for c in str(value or '') if c.isprintable() or c.isspace()).split())[:n]

def extract(src):
    with Image.open(src,formats=['JPEG','PNG']) as im:
        tags={}
        try:
            tags=IptcImagePlugin.getiptcinfo(im) or {}
        except Exception:
            pass
        def ip(key,n=300):
            v=tags.get((2,key))
            return clean(v[0] if isinstance(v,list) and v else v,n)
        raw=im.info.get('xmp') or im.info.get('XML:com.adobe.xmp') or next((v.split(b'\0',1)[1] for k,v in getattr(im,'applist',[]) if k=='APP1' and v.startswith(b'http://ns.adobe.com/xap/1.0/\0')),b'')
        if isinstance(raw,str):raw=raw.encode()
        root=ET.Element('empty')
        if raw and len(raw)<262144 and b'<!' not in raw and b'\0' not in raw:
            try:root=ET.fromstring(raw)
            except (ET.ParseError,ValueError,LookupError):pass
        def vals(key):
            out=[]
            for el in root.iter():
                if el.tag.split('}')[-1]==key:
                    out.extend(clean(t,1600) for t in el.itertext() if t.strip())
                for a,v in el.attrib.items():
                    if a.split('}')[-1]==key:out.append(clean(v,1600))
            return out[:64]
        def x(key):return next(iter(vals(key)),'')
        try:ex=im.getexif()
        except Exception:ex={}
        rights=ip(116,500) or x('rights')[:500] or clean(ex.get(33432),500)
        credit=x('Credit') or ip(110) or ip(115) or x('LicensorName')
        link=x('LicensorURL')
        match=re.fullmatch(r'https://(?:www\.)?shutterstock\.com/image-(?:photo|illustration|vector)/([0-9]{1,20})(?:\?.*)?',link)
        isstock=bool(match or re.search(r'\bshutterstock\b',credit+' '+rights,re.I))
        artist=x('creator') or ip(80) or clean(ex.get(315))
        if not artist and isstock:
            author=re.search(r'(?:^|[0-9]{4}\s+)([^/]{1,140})/Shutterstock\b',rights,re.I)
            if author:artist=author[1].strip()
        ids=[s for s in [ip(184),x('title'),match[1] if match else ''] if isstock and re.fullmatch('[0-9]{1,20}',s)]
        keywords=tags.get((2,25)) or vals('subject')
        if not isinstance(keywords,list):keywords=[keywords]
        stock=ids[0] if len(set(ids))==1 else ''
        license_info={}
        if stock:
            try:
                license_info=json.loads(Path(__file__).with_name('licenses.json').read_text()).get(stock,{})
            except (OSError,ValueError):pass
        return dict(verifiedLicense=license_info.get('license',''),licensed=license_info.get('licensed',''),artist=artist[:140],stock=ids[0] if len(set(ids))==1 else '',conflict=len(set(ids))>1,
            agency='Shutterstock' if isstock else '',copyright=rights,
            description=(x('description') or ip(120,1600) or ip(105) or clean(ex.get(270)))[:1600],
            keywords=[w.strip()[:90] for k in keywords[:80] for w in clean(k,1800).split(',') if w.strip()][:80],
            created=(x('CreationDate') or x('CreateDate') or ip(55))[:10],
            source=link.split('?')[0] if match else '',terms='https://www.shutterstock.com/license' if isstock else '')

def packet(m):
    # Never copy original XMP, GPS, file paths, creation dates or editor-only notes.
    artist=escape(clean(m.get('artist'),140))
    rights=escape(clean(m.get('copyright'),500))
    stock=m.get('stock','')
    agency='Shutterstock' if m.get('agency')=='Shutterstock' else ''
    data=''
    if artist:data+=f'<dc:creator><rdf:Seq><rdf:li>{artist}</rdf:li></rdf:Seq></dc:creator>'
    if rights:data+=f'<dc:rights><rdf:Alt><rdf:li xml:lang="x-default">{rights}</rdf:li></rdf:Alt></dc:rights>'
    if agency:
        data+='<photoshop:Credit>Shutterstock</photoshop:Credit><xmpRights:WebStatement>https://www.shutterstock.com/license</xmpRights:WebStatement>'
        if re.fullmatch('[0-9]{1,20}',stock):
            data+=f'<dc:identifier>{stock}</dc:identifier>'
            url=m.get('source','')
            if re.fullmatch(r'https://(?:www\.)?shutterstock\.com/image-(?:photo|illustration|vector)/'+stock,url):
                data+=f'<dc:source>{url}</dc:source>'
    return ('''<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/">'''+data+'</rdf:Description></rdf:RDF></x:xmpmeta>').encode() if data else b''

def stamp(dst,m):
    # Preserve the encoded pixels. Only process single-frame WebP produced by our apps.
    dst=Path(dst)
    data=dst.read_bytes()
    if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP':raise ValueError('WebP required')
    off=12
    chunks=[]
    flags=0
    wh=None
    while off<len(data):
        tag,n=struct.unpack_from('<4sI',data,off)
        end=off+8+n+(n%2)
        if end>len(data):raise ValueError('Bad WebP')
        if tag==b'VP8X':
            flags=data[off+8]&0x30
            wh=data[off+12:off+18]
        elif tag in (b'VP8 ',b'VP8L',b'ICCP',b'ALPH'):
            chunks.append(data[off:end])
        elif tag not in (b'XMP ',b'EXIF'):raise ValueError('Unexpected WebP chunk')
        off=end
    if wh is None:
        with Image.open(dst) as im:
            wh=b''.join((v-1).to_bytes(3,'little') for v in im.size)
            if 'A' in im.getbands():flags|=16
    x=packet(m)
    body=b'WEBPVP8X'+struct.pack('<II',10,flags|(4 if x else 0))+wh+b''.join(chunks)
    if x:body+=b'XMP '+struct.pack('<I',len(x))+x+b'\0'*(len(x)%2)
    with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
        f.write(b'RIFF'+struct.pack('<I',len(body))+body)
    os.replace(f.name,dst)

if __name__=='__main__':
    m=extract(sys.argv[1])
    if len(sys.argv)>2:
        if len(sys.argv)>3:m=json.loads(sys.argv[3])
        stamp(sys.argv[2],m)
    print(json.dumps(m,ensure_ascii=True))
