with players as (
    select pm.match_id,
           pm.player_slot,
           pm.item_0, pm.item_1, pm.item_2, pm.item_3, pm.item_4, pm.item_5,
           case when pm.hero_id = 150 then 'bex' else 'others' end as grp,
           pm.is_radiant = m.radiant_win as win,
           case when m.duration < 35 * 60 then '1: <35'
                when m.duration < 45 * 60 then '2: 35-45'
                else '3: 45+'
           end as bucket
    from player_matches pm
    join public_matches m on m.match_id = pm.match_id
),
totals as (
    select grp, bucket,
           count(*) as n_all,
           sum(win::int) as wins_all
    from players
    group by grp, bucket
),
player_items as (
    select distinct p.match_id, p.player_slot, p.grp, p.bucket, p.win, x.item_id
    from players p
    cross join lateral unnest(array[p.item_0, p.item_1, p.item_2, p.item_3, p.item_4, p.item_5]) as x(item_id)
    where x.item_id > 0
),
with_item as (
    select grp, bucket, item_id,
           count(*) as n_with,
           sum(win::int) as wins_with
    from player_items
    group by grp, bucket, item_id
),
diffs as (
    select w.grp, w.bucket, w.item_id,
           w.n_with,
           1.0 * w.wins_with / w.n_with as wr_with,
           t.n_all - w.n_with as n_without,
           1.0 * (t.wins_all - w.wins_with) / (t.n_all - w.n_with) as wr_without
    from with_item w
    join totals t
      on w.grp = t.grp
     and w.bucket = t.bucket
),
diffs2 as (
    select *,
           wr_with - wr_without as diff,
           wr_with * (1 - wr_with) / n_with + wr_without * (1 - wr_without) / n_without as var_diff
    from diffs
),
did as (
    select item_id, bucket,
           max(n_with) filter (where grp = 'bex') as n_bex,
           max(diff) filter (where grp = 'bex') as diff_bex,
           max(diff) filter (where grp = 'others') as diff_others,
           max(var_diff) filter (where grp = 'bex') as var_bex,
           max(var_diff) filter (where grp = 'others') as var_others
    from diffs2
    group by item_id, bucket
)
select ic.name, d.bucket, d.n_bex,
       round(d.diff_bex, 3) as diff_bex,
       round(d.diff_others, 3) as diff_others,
       round(diff_bex - diff_others, 3) as did,
       round((diff_bex - diff_others) - 1.96 * sqrt(var_bex + var_others), 3) as did_low,
       round((diff_bex - diff_others) + 1.96 * sqrt(var_bex + var_others), 3) as did_high
from did d
join item_class ic on ic.id = d.item_id
where ic.finished = true and d.n_bex >= 1000 and d.diff_others is not null
order by ic.name, d.bucket;
