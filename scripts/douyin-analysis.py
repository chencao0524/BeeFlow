"""Describe approved samples without rendering untrusted prose as instructions."""
import re

def analyze(row):
    if row.get('use')!='internal_analysis_only' or not re.fullmatch('S-[a-f0-9]{12}',row.get('sample','')):
        raise ValueError('样本缺少有效的内部分析标记')
    texts = row['text']
    tags, lines = set(), []
    for field in ('ItemTitle','Caption','Desc'):
        text = texts.get(field)
        if not isinstance(text,str):
            continue
        tag_pattern = r'(?<!\S)#[^#\s]+'
        tags.update(re.findall(tag_pattern,text))
        line = ' '.join(re.sub(tag_pattern,'',text).split())
        if line and line not in lines:
            lines.append(line)
    lead=re.split('[。！？!?\\n]',lines[0],1)[0] if lines else ''
    patterns={'提问':r'怎么|为什么|如何|吗$|呢$|到底|[?？]',
              '数字':r'\d+|[一二三四五六七八九十]+[个种步招分钟]',
              '对比':r'对比|区别|相比|之前|之后|前后|还是',
              '提醒':r'别再|千万|注意|避坑|不要'}
    flags=[k for k,v in patterns.items() if lines and re.search(v,lines[0][:len(lead)+1])]
    numbers={'点赞':'DiggCountI64','评论':'CommentCountI64','收藏':'CollectCount','分享':'ShareCountI64'}
    metrics={k:row['metrics'].get(v) for k,v in numbers.items()}
    if '提问' in flags:
        test='将同一问题改为先展示结果再提问，对照直接提问。'
    elif '数字' in flags:
        test='同一主题分别用具体数字和场景描述开场，数字必须有事实依据。'
    else:
        test='对照先展示结果与先提出用户难题，保持后续内容一致。'
    return dict(sample=row['sample'],sampled_at=row['sampled_at'],distinct_texts=len(lines),hashtags=len(tags),
                first_sentence_chars=len(lead),signals=flags,metrics=metrics,
                transcript=row.get('text_probe','untested'),hypothesis=test)


def display(row):
    result=analyze(row)
    print(result['sample'],result['sampled_at'])
    print('去除话题后独立文案数',result['distinct_texts'],'话题数',result['hashtags'],'首句字数',result['first_sentence_chars'],
          '首句信号','、'.join(result['signals']) or '未命中')
    print(' '.join(f"{k} {v if type(v) is int else '未知'}" for k,v in result['metrics'].items()))
    print('文稿检查',result['transcript'])
    if result['distinct_texts']:
        print('待验证的开场实验',result['hypothesis'])
