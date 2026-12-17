with bex as (
    select pm.match_id,
           pm.item_0, pm.item_1, pm.item_2, pm.item_3, pm.item_4, pm.item_5,
           (pm.is_radiant = m.radiant_win) as win,
           case when m.duration < 35 * 60 then '1: <35'
                when m.duration < 45 * 60 then '2: 35-45'
                else '3: 45+' end as bucket
    from player_matches pm
    join public_matches m on m.match_id = pm.match_id
    where pm.hero_id = 150
),
totals as (
    select bucket, count(*) as n_all, sum(win::int) as wins_all
    from bex
    group by bucket
),
bex_items as (
    select distinct b.match_id, b.bucket, b.win, x.item_id
    from bex b
    cross join lateral unnest(array[b.item_0, b.item_1, b.item_2, b.item_3, b.item_4, b.item_5]) as x(item_id)
    where x.item_id > 0
),
with_item as (
    select item_id, bucket, count(*) as n_with, sum(win::int) as wins_with
    from bex_items
    group by item_id, bucket
),
cmp as (
    select w.item_id, w.bucket,
           w.n_with,
           w.wins_with::numeric / w.n_with as wr_with,
           t.n_all - w.n_with as n_without,
           (t.wins_all - w.wins_with)::numeric / (t.n_all - w.n_with) as wr_without
    from with_item w
    join totals t on t.bucket = w.bucket
)
select ic.name, c.bucket, c.n_with,
       round(c.wr_with, 3) as wr_with,
       round(c.wr_without, 3) as wr_without,
       round(c.wr_with - c.wr_without, 3) as diff,
       round(c.wr_with - c.wr_without - 1.96 * sqrt(c.wr_with * (1 - c.wr_with) / c.n_with + c.wr_without * (1 - c.wr_without) / c.n_without), 3) as diff_low,
       round(c.wr_with - c.wr_without + 1.96 * sqrt(c.wr_with * (1 - c.wr_with) / c.n_with + c.wr_without * (1 - c.wr_without) / c.n_without), 3) as diff_high
from cmp c
join item_class ic on ic.id = c.item_id
where ic.finished
  and c.n_with >= 1000
order by ic.name, c.bucket;
