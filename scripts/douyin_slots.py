"""Offline arithmetic only. No browser, account or submissions."""
import argparse
import datetime as dt

CN=dt.timezone(dt.timedelta(hours=8))
def _minutes(value):
    t = dt.datetime.strptime(value, '%H:%M')
    return t.hour * 60 + t.minute


def slots(start, count, busy=(), *, earliest='08:00'):
    """Plan an hourly run from the start of the window, keeping existing times fixed."""
    if start.utcoffset() is None:
        raise ValueError('输入时间应含时区')
    day = start.astimezone(CN).date() + dt.timedelta(days=1)
    lo, hi = _minutes(earliest), 20 * 60
    if not 8 * 60 <= lo <= hi:
        raise ValueError('起排时间须在 08:00 至 20:00 之间')
    reserved = {_minutes(value) for value in busy}
    free = [m for m in range(lo, hi + 1) if m not in reserved]
    if type(count) is not int or not 1 <= count <= len(free):
        raise ValueError('次日窗口内的可用分钟不足或数量无效')

    def at(m):
        return dt.datetime.combine(day, dt.time(*divmod(m, 60)), CN)

    # Keep a single post near 14:00. For a series use the earliest available
    # times. At a fixed gap, the earliest possible next slot maximizes capacity.
    distance = {m: min((abs(m - t) for t in reserved), default=60) for m in free}
    if count == 1:
        return [at(min(free, key=lambda m: (-min(60, distance[m]), abs(m - 840), m)))]
    for gap in (*range(60, 4, -5), 4, 3, 2, 1):
        times = []
        for m in free:
            if distance[m] < gap or (times and m - times[-1] < gap):
                continue
            times.append(m)
            if len(times) == count:
                return [at(t) for t in times]
    raise ValueError('无法在次日窗口内排入全部作品')


def main():
    p=argparse.ArgumentParser(prog='./beeflow douyin slots',description='仅计算次日建议值。单条默认 14:00，多条从 08:00 起每小时一条，排不下才缩短间隔。')
    p.add_argument('count',type=int)
    p.add_argument('--submitted',type=dt.datetime.fromisoformat,help='本批首次提交时间，ISO 8601 含时区。默认当前北京时间')
    p.add_argument('--busy',action='append',default=[],help='同一账号次日已占用的 HH:MM，可重复')
    p.add_argument('--earliest',default='08:00',help='本组最早可选的北京时间 HH:MM，默认 08:00')
    args=p.parse_args()
    try:data=slots(args.submitted or dt.datetime.now(CN),args.count,args.busy,earliest=args.earliest)
    except ValueError as e:p.error(str(e))
    print('北京时间建议值，未提交')
    for i,t in enumerate(data,1):print('%02d'%i,t.isoformat(timespec='minutes'))
if __name__=='__main__':main()
