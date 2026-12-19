"""Find complete supporting clauses inside already authorized sections."""
import math
import re
from collections import Counter
from quality_search import terms, expand

def clean(text):
    text=re.sub(r'(?m)^\s*#{1,6}\s+','',text)
    text=re.sub(r'(?m)^([ \t]*)[-+*]\s+(?:\[ \] )?',r'\1• ',text)
    return re.sub(r'[\*_]+','',text).strip()

def blocks(body):
    """Keep indented children with the parent, including Markdown subheadings."""
    groups=[]
    for raw in body.splitlines():
        if raw.strip()=='---' and groups:break
        if not raw.strip() or raw.startswith(('#','---')):continue
        line=clean(raw)
        if not line or line.startswith('|:'):continue
        if not groups or (not raw[0].isspace() and (
            re.match(r'^\*\*|^\d+[.)] |^\|',raw)
            or (re.match(r'^[*+-]\s',raw) and not groups[-1][0].startswith('**'))
            or not groups[-1][0].startswith('**') and not re.match(r'^[-*+]|\d+[.)]',groups[-1][0]))):
            groups.append([raw,line])
        else:
            groups[-1].append(line)
    result=[]
    lead=""
    for g in groups:
        part="\n".join(g[1:])
        if part.endswith(":") and re.search(r"^(?:если|при |когда |в случае|для |после |перед |до )",part,re.I):
            lead=part
        elif lead and re.match(r"^(?:\d+[.)]|•)",part):
            part=lead+"\n"+part
        else:lead=""
        result.append(part)
    return result

def points(q,body,title=""):
    parts=blocks(body)
    if not parts:return []
    words=set(terms(q))
    scope=set(terms(title))
    specific=words-scope-set(terms(body.splitlines()[0]))
    # Preserve subsection codes and single-letter classes (including mixed scripts).
    def labels(s):
        return set(re.findall(r'(?i)\b(?:[а-яa-z]{1,3}\d+|\d+|[а-яa-z](?=[ »:.)]))\b',s.lower().translate(str.maketrans('abc','авс'))))-set('ависуокязн')
    query_labels=labels(q)
    freq=Counter(w for p in parts for w in set(terms(p)))
    def rank(p):
        tokens=set(terms(p))
        score=sum((1.0 if w in tokens else .5 if tokens.intersection(expand(w)) else 0)
                   *(.40 if specific and w in scope else 1)*(1+math.log((1+len(parts))/(1+freq[w]))) for w in words)
        score+=1.8*len(query_labels&labels(re.sub(r"^\d+[.)]\s+", "", p)))
        if re.search(r"где|куда|в каком|на каком",q,re.I):
            score+=.9*bool(re.search(r"\b(в|во|на|под|близ|рядом|около|через)\s+",p,re.I))
        if re.search(r"до начала|перед|прежде",q,re.I):
            score+=1.15*bool(re.search(r"только после|начина|убедит|предваритель|должн|перед ",p,re.I))
        if len(p)<50 and p.endswith(":"):score-=.6
        if re.search(r'сколько|срок|процент|минут|часов|максим|миним|когда|периодич|часто',q,re.I):
            if re.search(r'\d\s*(?:%|час|д[не]|нед|мин|мес|руб|сек)|ежедн|ежемес|кажд|раз в |еженед|квартал|периодич',p,re.I):score+=1.35
        if re.search(r'кто|кому|обязан|ответств|что такое|означа|понимают',q,re.I):
            score+=len(words&set(terms(re.split(r'[:—]',p)[0][:60])))
        if re.search(r'сколько',q,re.I) and re.search(r'\b(дв[ае]|тр[ие]|четыре|пять|шесть)\b',p,re.I):score+=1.5
        if re.search(r'ответственност|подлежит разглашению|конфиденциал',p,re.I) and not re.search('ответственност|конфиденциал',q,re.I):score-=1
        # Prioritize the correct range and keep extra conditions visible.
        match=compatible_amount(q,p)
        if match is not None:score+=6 if match else -6
        if re.search(r'процент|скольк|огранич|преде|максим|миним|дол[яию]',q,re.I):
            if re.search(r'\d\s*%|\d+\s+\w+|кажд|более|менее|максим|миним',p,re.I):score+=.8
        return score
    return sorted(((rank(p),i,p) for i,p in enumerate(parts)),key=lambda x:-x[0])

def passages(q,body,title=''):
    """Use a complete unit as anchor and a second unit only if relevant."""
    ranked=points(q,body,title)
    if not ranked:return [clean(body)]
    score,i,primary=ranked[0]
    broad=re.search(r'требовани[яй]|порядок действий|пошагов|какие (?:меры|шаги|действия|этапы)|как (?:оформить|зарегистрировать|создать|проходит)',q,re.I)
    if amount(q) is not None and any(compatible_amount(q,item[2]) is True for item in ranked):
        return [primary]
    if broad or score<1 or (not (set(terms(q))-set(terms(title+" "+body.splitlines()[0])) ) and len(ranked)>1) or (len(ranked)>2 and ranked[2][0]>=.94*score):
        return [clean(body)]
    chosen=[primary]
    if len(ranked)>1:
        second,j,other=ranked[1]
        if second>=max(1.45,.64*score) and not other.endswith(":") and len(primary)+len(other)<940:
            chosen.append(other)
    return chosen

def conflict(body,others):
    """Avoid choosing between competing schedules for the same procedure."""
    def weekdays(text):
        return {w[:4].lower() for w in re.findall(r'(?i)\b(понедельник|вторник|сред[ау]|четверг|пятниц[ау]|суббот[ау]|воскресенье)\b',text)}
    for other in others:
        a,b=weekdays(body),weekdays(other)
        if a and b and a!=b and len(set(terms(body))&set(terms(other)))>=6:
            return True
    return False

def consistent(answer,context):
    """A model's YES cannot authorize a new actor, condition or inversion."""
    def lemmas(text):
        return {w[:4] for w in terms(text) if len(w)>=4}
    # Allow a neutral linking verb, not a new factual predicate.
    extra=lemmas(re.sub(r'\bсоставля(?:ет|ют)\b','',answer,flags=re.I))-lemmas(context)
    if extra-{'след','необ','долж','нужн','треб','имее','кото','явля','можн','пров'}:return False
    for word in ('не','только','нельзя','запрещено','без','всегда','все','исключительно','лишь'):
        if re.search(r'\b'+word+r'\b',answer,re.I) and not re.search(r'\b'+word+r'\b',context,re.I):
            return False
    for line in context.splitlines():
        if (re.search(r'\bне\s+(?!менее|более|позднее|ранее|реже|чаще)',line,re.I)
                and len(lemmas(line)&lemmas(answer))>=2 and not re.search(r'\bне\b',answer,re.I)):
            return False
    # Do not let a condition migrate to another item or disappear from a summary.
    normalized=lambda s:re.sub(r'\s+',' ',s.lower().replace("ё","е")).strip()
    for line in context.splitlines():
        # If a conditional clause is quoted, preserve its qualification.
        qualifier=re.search(r'решение принима|при условии|за исключением|только при|если |кроме |по согласованию|в случае ',line,re.I)
        shared=lemmas(line)&lemmas(answer)
        if qualifier and len(shared)>=2 and qualifier[0].lower() not in answer.lower():
            return False
    if re.search(r"\bесли |\bпри условии |\bза исключением ",context,re.I) and not re.search(r"\bесли |\bпри условии |\bза исключением ",answer,re.I):
        return False
    if normalized(answer).strip(' .') in normalized(context):
        return True
    # Distinguish two milestones measured in the same units (e.g. response vs resolution).
    values=r'(?<!\d)(\d+(?:[.,]\d+)?)\s*(%|час|мин|дн|ден|руб|месяц|сек|метр)'
    for n,unit in re.findall(values,answer.lower()):
        lines=[l for l in context.lower().splitlines() if any(u==unit for _,u in re.findall(values,l))]
        support=[l for l in lines if (n,unit) in re.findall(values,l)]
        if len(lines)>1:
            if len(support)!=1 or len(re.findall(values,answer.lower()))!=1:return False
            specific=lemmas(support[0])-lemmas(' '.join(l for l in lines if l!=support[0]))
            if not specific&lemmas(answer):return False
    return True

def amount(text):
    """Read an explicit monetary amount without interpreting identifiers as numbers."""
    number=re.search(r'(?<!\w)(\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?)\s*(тыс\w*\.?|млн\.?|миллион\w*)?\s*(?:руб|₽)',text,re.I)
    if not number:return None
    scale=number[2] or ""
    factor=1000 if scale.lower().startswith("тыс") else 1000000 if scale else 1
    from decimal import Decimal
    return Decimal("".join(number[1].split()).replace(",","."))*factor

def compatible_amount(query,clause):
    """Match the direction of a comparison. Multiple criteria stay in context."""
    asked=amount(query)
    boundary=amount(clause)
    if asked is None or boundary is None:return None
    op=re.search(r'\b(до|не более|не менее|менее|свыше|более|от|выше)\s+\d',clause,re.I)
    if not op or asked==boundary:return None
    return (asked<boundary)==(op[1].lower() in ("до","не более","менее"))

def need_scope(query):
    """A role or a generic action alone cannot identify an applicable policy."""
    raw=re.findall(r'[а-яa-z0-9]+',query.casefold().replace('ё','е'))
    if len(raw)>12 or any(x.isdigit() or any(ch.isdigit() for ch in x) for x in raw):return False
    generic=set(terms("""процесс вопрос дело нужно период дата число можно срок когда как часто сколько долго который надо
      действие данные документ акт инструкция заявка форма отчет правило порядок процедура информация
      отчетность требования сколько условия время место пример мне каждые будет могу нужно бывает вообще
      изменение работа контроль проверка проведение согласование подать получить это кто если ситуация делать
      надо сотрудник пользователь ответственный есть сумма какой этот эти такой стоимость часто срок ли система
      оформление заявка надо делать нашей все сейчас мне нас этому назначение подскажите скажите пожалуйста"""))
    topics=[]
    for token in raw:
        ws=terms(token)
        if not ws or ws[0] in generic:continue
        if re.search(r'(?:ть|ться|ется|ются|ает|ают|яет|яют|ует|уют|ите|итеся|ешь|ут|ется|ете|йте|уюсь)$',token):continue
        topics.append(ws[0])
    return not topics or (len(set(topics))==1 and len(set(terms(query)))<=2 and len(raw)<=8)

def fact_text(text):
    """Exclude numbering, including headings, before verifying any number."""
    return re.sub(r'(?m)^\s*(?:#{1,6}\s*)?(?:\d+[.)])+(?=\s+)', '', text)

def scope_guard(query, title, body, titles):
    """Return no candidate if it only matches generic wording, ask about missing scope."""
    content=set(terms(query))
    context=set(terms(title+" "+body))
    hits={w for w in content if set(expand(w))&context}
    common=set(terms("""руководитель товар предприятие операция услуга запрос сообщение сотрудник заказ форма
      проверка система оформлять порядок норма торговый уровень срок отдел компании программа работа документ
      инструкция количество регламент данные контроль правила организация стоимость список процедура письмо
      соответствие общий образец результат стоимость руководство условия утвержденный действий магазин информация
      сеть работы приказ качество заявка тип основной первый пример действие показать клиент проблема представить"""))
    if not (hits-common) and len(content)>=4:return 'refuse'
    # A short request that could apply to several distinct processes.
    overlap=[len(set(terms(t))&content) for t in set(titles)]
    if (len(content)<=4 and len(overlap)>=3 and max(overlap)<2
            and not re.search(r'[0-9]|[А-ЯЁA-Z]{2,}|«',query)):
        return 'clarify'
    return ''

def excerpt_relevant(query,excerpt):
    if len(excerpt.split())<3 or excerpt.rstrip().endswith(':'):return False
    if re.search(r'сколько|какой (?:процент|срок)|доля|лимит|порог',query,re.I):
        # If the draft was rejected, a generic heading is no substitute for a quantity.
        if not re.search(r'\d|одн|два|двух|три|четыр|пят|срок|кажд|бессроч|лимит|все|ежедн|ежемес|ежегод|перв|немедлен|раз в',fact_text(excerpt),re.I):
            return False
    return True
