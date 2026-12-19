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
    if any(c.isdigit() for c in word):return normalize_codes(word)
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

# Correct a Russian word only against vocabulary visible to this role.
# A whole word is used, not a short stem that could stand for unrelated words.
def vocabulary(cat,role):
    cache=cat.__dict__.setdefault("_word_search",{})
    if role in cache:return cache[role]
    db,ids,_=cat.db[role]
    import sqlite3
    try:
        # This is an in-memory FTS5 database already partitioned by role.
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.wordstats USING fts5vocab(main,docs,'row')")
        vocab=Counter({w.replace("ё","е"):n for w,n in db.execute(
            "SELECT term,doc FROM temp.wordstats WHERE length(term) BETWEEN 4 AND 30")})
    except sqlite3.OperationalError:
        vocab=Counter()
        for k in ids:
            if cat.allowed(role,k):
                vocab.update(set(tokens(cat.read(role,k)[1])))
    cache[role]=vocab
    return vocab

def correction(word,vocab):
    """Single edit or adjacent transposition; ambiguous stems stay unchanged."""
    if word in vocab or word in _SKIP or not re.fullmatch("[а-я]{5,24}",word):
        return word
    options={}
    def consider(v):
        if v in vocab:
            s=stem(v)
            options[s]=max(options.get(s,(0,"")),(vocab[v],v))
    for i in range(len(word)+1):
        a,b=word[:i],word[i:]
        if b:
            consider(a+b[1:])
            if len(b)>=2:consider(a+b[1]+b[0]+b[2:])
        for letter in "абвгдежзийклмнопрстуфхцчшщъыьэюя":
            consider(a+letter+b)
            if b:consider(a+letter+b[1:])
    scored=sorted(options.values(),reverse=True)
    if scored and (len(scored)==1 or scored[0][0]>=4*scored[1][0]):
        return scored[0][1]
    return word

def normalize_codes(s):
    return s.casefold().replace("ё","е").translate(str.maketrans("авекмнорстух–‑", "abekmhopctyx--"))

def identifiers(q):
    """No prefix or fuzzy matching on documentary codes."""
    tags=re.findall(r"(?<![а-яa-z0-9])(?:[а-яa-z]{1,14}\d*[а-яa-z]*[-_]\d+(?:[-_]\d+)*|[а-яa-z]{1,10}\d+[а-яa-z]*)(?![а-яa-z0-9])",normalize_codes(q))
    return [re.compile(r"(?<![а-яa-z0-9])"+re.escape(tag)+r"(?![а-яa-z0-9])") for tag in tags]

def search(cat,role,q):
    if role not in cat.db:return []
    tags=identifiers(q)
    vocab=vocabulary(cat,role)
    adjusted=[correction(w,vocab) for w in tokens(q)[:50]]
    lookup=" ".join(adjusted)
    words=list(dict.fromkeys(terms(lookup)))[:22]
    if not words:return []
    db,ids,ix=cat.db[role]
    docs,title,freq=titles(cat,role)
    n=len(title)
    if not n:return []
    # Avoid silently redirecting an explicit distribution centre to another site.
    place=re.search(r"(?:\bРЦ|распределительн\w*\s+центр\w*)\s+[«\"]?([А-ЯЁ][а-яё]{3,})\b",q)
    named=stem(place[1].lower().replace("ё","е")) if place else None
    if named and not freq[named]:return []
    names=[set(terms(s)) for s in re.findall(r'[«"]([^»"]{2,65})[»"]',q)]
    # Explicit sites and named organisational units must be evidenced locally,
    # even if a generic process elsewhere has a very similar description.
    for obj in re.findall(r'(?i:\b(?:филиал|склад|город|магазин|площадк|отделени|кластер)\w*)\s+([А-ЯЁ][а-яё]{3,})\b',q):
        names.append(set(terms(obj)))
    for unit in re.findall(r'(?i)\b(?:директор|руководител|начальник)\w*\s+([а-яё]{5,}(?:а|я|ия|ща))\b',q):
        if unit not in _SKIP:names.append(set(terms(unit)))
    def applicable(uid):
        return not named or named in title[uid]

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
    reserve=[]
    # Demand a term beyond generic administrative language in the fallback
    # channel, or generic checklists compete with unrelated policies.
    boiler=set(terms("общие требования регламент сотрудник утверждение список документ информация порядок контроль работа дата срок инструкция начальник форма директор магазин центр данные процесс ответственный согласование проверка действие компания"))
    quantified=bool(re.search(r"скольк|процент|дол[яию]|предел|лимит|миним|максим|объ[её]м|норматив|сумм|размер|длительн|порог",q,re.I))
    ratio=bool(re.search("процент|дол[яию]|%",q,re.I))
    for k in sorted(pool):
        uid=k[:16]
        if uid not in title_scores or not cat.allowed(role,k):continue
        label,body=cat.read(role,k)
        if tags:
            data=normalize_codes(label+" "+body)
            if any(not rx.search(data) for rx in tags):continue
        if len(body)<35 or body.startswith("# "):continue
        tok=terms(body)
        bt=set(tok)
        if any(not name.issubset(bt|title[uid]) for name in names):continue
        heading=set(terms(body.splitlines()[0])) if body.startswith("#") else set()
        hit=set(words)&bt
        matched=set(words)&(bt|title[uid])
        matches=matched|{w for w in words if aliases[w]&(bt|title[uid])}
        if len(words)>=4 and not (matches-boiler):continue
        score=dense.get(k,0)
        exact=bool(hit) and len(matches)>=min(2,len(words))
        if len(words)>=5 and len(matches)<=.5*len(words):
            exact=exact and len(matches)>=.34*len(words) and score>=.89
        if not exact:
            # Relax coverage only for strong semantic matches with independent
            # textual support. Never use a document title as the sole evidence.
            supporting={w for w in matches if w in bt or aliases[w]&bt}
            if not supporting or not (matches-boiler):continue
            if len(matches)<2 and (score<.885 or len(words)>4):continue
            if score<.86 or len(matches)<.28*len(words):continue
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
        # Score the type of information requested as well as subject similarity.
        if quantified:
            prose=re.sub(r"(?m)^(?:#+.*|\s*\d+[.)]\s*)","",body)
            has_measure=bool(re.search(r"\d+\s*(?:%|[А-Яа-яЁё]{2,})|\b(?:перв|кажд|более|менее|дважды|миним|максим)",prose,re.I))
            if has_measure:relevance+=1.35
            if ratio and "%" in prose:relevance+=1.55
            if not has_measure and "назначение" in body[:65].lower():relevance-=1.4
        if exact:result.append((relevance,k))
        else:reserve.append((relevance,k))
    ordered=sorted(result+[(score-.85,key) for score,key in reserve],reverse=True)
    return [key for _,key in ordered if cat.allowed(role,key)][:5]
