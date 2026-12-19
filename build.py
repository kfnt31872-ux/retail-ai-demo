"""Offline build: python build.py /path/to/Dataset.zip"""
import hashlib, json, re, sys, unicodedata, zipfile, gzip
from pathlib import Path

def clean(t):
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r'(?i)https?://\S+|\S+@\S+|(?:\+?\d[ ()-]*){10,}|\b[\w-]{32,}\b','[скрыто]',t)
    t = re.sub(r'(?im)^.*(?:парол[ья]|логин:|токен:|api.key|подпись:|фамилия:|ФИО:).*$', '[скрыто]', t)
    t = re.sub(r'\b[А-ЯЁ][а-яё-]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.|[А-ЯЁ]\.\s*[А-ЯЁ]\.\s*[А-ЯЁ][а-яё-]+|\b[А-ЯЁ][а-яё-]+ [А-ЯЁ][а-яё-]+ [А-ЯЁ][а-яё-]+\b','[скрыто]',t)
    t = re.sub(r'\b[А-ЯЁ][а-яё]+(?:ов|ев|ин|ова|ева|ина) [А-ЯЁ][а-яё]+\b|\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.','[скрыто]',t)
    t = re.sub(r'\b[А-ЯЁ][а-яё]+(?:ович|евич|овна|евна)\b','[скрыто]',t)
    return t.strip()

def parts(t):
    for section in re.split(r'(?m)(?=^#{2,4} )',t):
        while len(section)>850:
            end=max(section.rfind('\n',420,850),section.rfind('. ',420,850))+1
            if end<2: end=section.rfind(' ',420,850)
            if end<1: end=850
            yield section[:end].strip()
            section=section[end:].strip()
        if section.strip(): yield section.strip()

def build(file):
    catalog=[]
    with zipfile.ZipFile(file,metadata_encoding='utf8') as archive:
        for entry in archive.infolist():
            if not entry.filename.endswith('.md'): continue
            raw=archive.read(entry)
            text=clean(raw.decode('utf-8-sig'))
            title=text.splitlines()[0].strip('# ')[:200]
            uid=hashlib.sha256(unicodedata.normalize('NFC',entry.filename).encode()).hexdigest()[:16]
            version=hashlib.sha256(raw).hexdigest()[:16]
            level=1 if re.search('инструкц|памятк|руководство пользователя|регламент (учета|обработки)',title,re.I) else 2
            if re.search('бюджет|оплат[ые] труда|зарплат|премир|аудит|финанс|управлен|руководител|директор|персональн|безопасност',title,re.I): level=2
            active=not re.search(r'(?im)^.{0,5}статус.{0,12}(архив|утратил|отмен|не действ|проект|устарел)',text)
            chunks=[]
            for piece in parts(text):
                public=title=='Регламент управления программой лояльности «Программа А»' and piece.startswith('### 3.3. Начисление и списание бонусов')
                chunks.append([0 if public else level,piece])
            catalog.append(dict(id=uid,title=title,version=version,active=active,level=level,chunks=chunks))
    assert len({x['id'] for x in catalog})==len(catalog)==1244
    with gzip.open('catalog.json.gz','wt',encoding='utf8') as out: json.dump(catalog,out,ensure_ascii=False)
    print(len(catalog),sum(len(x['chunks']) for x in catalog),sum(not x['active'] for x in catalog))
if __name__=='__main__': build(sys.argv[1])
