"""Role-scoped hybrid search; rules use corpus statistics, never test cases."""
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache

_SKIP=set("""как какие какой какая каков какова каком каких какую каким какого какому кому куда что где когда кто по если или можно про насчет насчёт долго почему чтобы нужно надо зачем бывает следует делать делаю должна должны может должен выполняют будет уже наши нас она они раз наш тому свое этот эта это для тот под такой такое такую еще тем его мне при после перед чем сколько каждый который только моего""" .split())
# Group short stems to handle inflection and obvious workplace paraphrases.
_GROUPS=(
    ("балл","бонус"),("плати","оплат","запла","распл"),("стоим","цен"),("касс","ккт"),
    ("кэш","кеш"),("неисп","полом","слома"),("акб","аккум"),
    ("прове","свер","свери","сверя","сравн","контр"),("проис","инцид"),("вез","отпра","доста"),
    ("брак","дефек"),("дейст","длите","срок","годно","сгоря","сгора","истек"),("запро","заявк"),
    ("уведо","сообщ","опове"),("покуп","клиен"),("выгру","разгр"),
    ("часто","перио","регул"),("преми","поощр"),("ошибо","ошибк"),("безоп","обезо"),("начал","начин"),
)
def tokens(text):
    return re.findall(r"[а-яa-z0-9]+",text.lower().replace("ё","е"))

@lru_cache(maxsize=18000)
def stem(word):
    if word in ("мая","мае","май"):return "май"
    if word.startswith(("оператор","операци")):return word[:7]
    if word.startswith("преми"):return "преми"
    if len(word)>=4:
        word=re.sub(r"(ами|ую|ого|его|ему|ому|ой|ая|ые|ый|ов|ия|ий|ие|ию|ям|ом|ем|ой|ых|ым|ах|ам|ях|а|е|у|ы|и|я|ю)$","",word)
    return word[:5] if len(word)>=3 else word

def terms(text):
    return [stem(w) for w in tokens(text) if w not in _SKIP and (len(w)>=3 or w.isdigit() or w in ("цп","рц","тс") or any(c.isdigit() for c in w))]

def expand(term):
    for group in _GROUPS:
        if term in group:return group
    return (term,)

def titles(cat,role):
    """Make per-role title statistics separately from the other roles."""
    cache=cat.__dict__.setdefault("_title_search",{})
    if role in cache:return cache[role]
    docs=defaultdict(list)
    for k in cat.db[role][1]:
        if cat.allowed(role,k):
            docs[k[:16]].append(k)
    title={uid:set(terms(cat.read(role,keys[0])[0])) for uid,keys in docs.items()}
    freq=Counter(w for words in title.values() for w in words)
    cache[role]=docs,title,freq
    return cache[role]

def search(cat,role,q):
    if role not in cat.db:return []
    words=list(dict.fromkeys(terms(q)))[:22]
    if not words:return []
    db,ids,ix=cat.db[role]
    docs,title,freq=titles(cat,role)
    n=len(title)
    if not n:return []
    # Avoid silently redirecting an explicit distribution centre to another site.
    place=re.search(r"(?:\bРЦ|распределительн\w*\s+центр\w*)\s+[«\"]?([А-ЯЁ][а-яё]{3,})\b",q)
    named=stem(place[1].lower().replace("ё","е")) if place else None
    if named and not freq[named]:return []
    code=re.search(r"(?i)\b[а-яa-z]{2,}\d*(?:[а-яa-z]+)?[-_]\d+(?:[-_]\d+)*",q)
    def applicable(uid):
        if named and named not in title[uid]:return False
        if code:
            k=next((k for k in docs[uid] if cat.allowed(role,k)),None)
            if k is None or code[0].lower() not in cat.read(role,k)[0].lower():return False
        return True

    # Title rarity highlights explicit branch names, numbers and abbreviations.
    weights={w:1.0+(.8*math.log((n+1)/(freq[w]+1))/math.log(n+1) if freq[w] else 0) for w in words}
    if freq.get("рц"): weights["рц"]=.2
    aliases={w:set(expand(w))-{w} for w in words}
    title_scores={uid:sum(weights[w] if w in t else .4 if aliases[w]&t else 0 for w in words)
                  for uid,t in title.items() if applicable(uid)}
    if not title_scores:return []
    # Grab the strongest title matches with all their sections. Short headings
    # should remain searchable even when not among the best dense matches.
    pool=set()
    for uid in sorted(title_scores,key=title_scores.get,reverse=True)[:12]:
        if title_scores[uid] < 1.15:break
        pool.update(docs[uid])
    expr=" OR ".join('"'+w+'"*' for w in words)
    lex=[ids[r[0]-1] for r in db.execute("SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,0.3,1) LIMIT 100",(expr,))]
    ranks={k:1/(1+i/10) for i,k in enumerate(lex)}
    pool.update(lex)
    dense={}
    if cat.vectors is not None and len(ix):
        import numpy as np
        from rag import encode
        query=encode(["query: "+q])[0]
        # Filter inactive or revoked references before the dot product.
        active=[i for i,k in enumerate(ids) if k[:16] in title_scores and cat.allowed(role,k)]
        sim=cat.vectors[[ix[i] for i in active]]@query
        order=np.argsort(-sim)[:100]
        pool.update(ids[active[j]] for j in order if sim[j]>=.75)
        dense={ids[i]:float(sim[j]) for j,i in enumerate(active) if ids[i] in pool}
    def_words=bool(re.search("что такое|понимают|означа|определени|расшифр",q,re.I))
    result=[]
    for k in sorted(pool):
        uid=k[:16]
        if uid not in title_scores or not cat.allowed(role,k):continue
        _,body=cat.read(role,k)
        if len(body)<35 or body.startswith("# "):continue
        tok=terms(body)
        bt=set(tok)
        heading=set(terms(body.splitlines()[0])) if body.startswith("#") else set()
        hit=set(words)&bt
        matched=set(words)&(bt|title[uid])
        matches=matched|{w for w in words if aliases[w]&(bt|title[uid])}
        if not hit or len(matches)<min(2,len(words)):continue
        if len(words)>=5 and len(matches)<=.5*len(words):
            # Strong semantic evidence can recover longer colloquial requests
            # with a low number of literal hits.
            if len(matches)<.34*len(words) or dense.get(k,0)<.89:continue
        # Title hits give document identity. Emphasize the remaining terms to
        # discriminate between sections inside that document.
        focus={w for w in words if w not in title[uid] and not aliases[w]&title[uid]}
        text_score=sum((1.5 if w in focus else .25)*(1 if w in hit else .56 if aliases[w]&bt else 0) for w in words)
        headings=sum((1.4 if w in focus else .15) for w in words if w in heading)
        phrase=sum(.7 if a in focus or b in focus else .1 for a,b in set(zip(words,words[1:]))&set(zip(tok,tok[1:])))
        relevance=(1.5*title_scores[uid]+text_score+headings+phrase+
                   .7*ranks.get(k,0)+27*(dense.get(k,.75)-.75))
        if "роли" in body[:42].lower():
            relevance+=.9 if re.search(r"кто|ответствен|обязан|рол[ьяи]",q,re.I) else -.65
        if re.search(r"когда|сколько|срок|как часто|период",q,re.I):
            if re.search(r"минут|час|дн[яе]|день|месяц|ежедн|ежемес|периодич|квартал",body,re.I):
                relevance+=.7
        if def_words and ("опред" in heading or "терми" in heading):relevance+=2
        if "назна" in heading or "облас" in heading or "общие сведения" in body[:60].lower():
            relevance-=1.1
        result.append((relevance,k))
    return [key for _,key in sorted(result,reverse=True)[:5]]
