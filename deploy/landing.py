from pathlib import Path
import html,json,re,shutil,sys
from PIL import Image,ImageOps
from credits import extract,packet

labels={'main-photo':'Electrical panel maintenance','main-photo-2':'Industrial switchgear',
        'electrical-installation':'Electrical installation','lighting-technology':'Lighting technology',
        'electrical-measurements':'Electrical measurements','design-electrical-installations':'Electrical design',
        'repair-of-electrical-installations':'Electrical repairs','smart-home':'Smart home'}
def prepare(src,assets):
    manifest={}
    private={}
    assets.mkdir()
    for name in labels:
        jpg=src/(name+'.jpg')
        if not jpg.is_file():continue
        m=extract(jpg)
        private[name]=m
        if not (m['agency'] and m['artist'] and m['stock']):
            print('Review original manually:',name,flush=True)
            continue
        with Image.open(jpg,formats=['JPEG']) as im:
            if max(im.size)>16383 or im.width*im.height>100000000:continue
            with ImageOps.exif_transpose(im) as out:
                out.info.clear()
                out.save(assets/(name+'.webp'),'WEBP',quality=90,method=3,xmp=packet(m))
                manifest[name]={**{k:m[k] for k in ('artist','stock','copyright','source','terms')},'width':out.width,'height':out.height}
        print(name,'OK',flush=True)
    (assets.parent/'inventory.json').write_text(json.dumps(private,ensure_ascii=False,indent=2))
    if not manifest:raise SystemExit('No matching credits in masters. Existing landing page unchanged.')
    (assets/'manifest.json').write_text(json.dumps(manifest))

def apply(stage,assets):
    page=stage/'index.html'
    text=page.read_text()
    items=[]
    notes=[]
    dest=stage/'img'/'credited'
    dest.mkdir(exist_ok=True)
    for name,m in json.loads((assets/'manifest.json').read_text()).items():
        label=labels[name]
        pat=r'<img\b[^>]*\bsrc="img/srcset/mainpage/'+re.escape(name)+r'-\d+w\.avif"[^>]*>'
        tags=re.findall(pat,text)
        if len(tags)!=1:continue
        url='img/credited/'+name+'.webp'
        original=tags[0]
        updated=re.sub(r'\bsrc="[^"]+"','src="'+url+'"',original).replace('alt=""','alt="'+label+'"').replace('alt="comenergycompany.com"','alt="'+label+'"')
        text=text.replace(original,updated)
        shutil.copyfile(assets/(name+'.webp'),stage/url)
        (stage/url).chmod(0o644)
        credit=m['artist']+' / Shutterstock'
        notes.append(html.escape(label+' — '+credit))
        obj={'@type':'ImageObject','contentUrl':'https://comenergycompany.com/'+url,'creditText':credit,
            'identifier':m['stock'],'creator':{'@type':'Person','name':m['artist']},'width':m['width'],'height':m['height']}
        for key,field in [('copyrightNotice','copyright'),('license','terms'),('acquireLicensePage','source')]:
            if m[field]:obj[key]=m[field]
        items.append(obj)
    if not items:raise SystemExit('No matching images in landing page')
    schema=json.dumps({'@context':'https://schema.org','@graph':items}).replace('<',r'\u003c')
    note='<details style="background:white;color:#17474a;padding:1em;font:14px/1.6 sans-serif"><summary>Image credits</summary>'+'<br>'.join(notes)+'</details>'
    page.write_text(text.replace('</head>','<script type="application/ld+json">'+schema+'</script></head>').replace('</body>',note+'</body>'))
    print('Landing credits:',len(items))
if __name__=='__main__':
    {'prepare':prepare,'apply':apply}[sys.argv[1]](Path(sys.argv[2]),Path(sys.argv[3]))
