create table pos_all as
with r as (
    select pm.match_id, pm.is_radiant, pm.hero_id, pm.gold_per_min,
           (pm.is_radiant = m.radiant_win) as win,
           row_number() over w_lh + row_number() over w_gpm + row_number() over w_xpm + rank() over w_heal as score
    from player_matches pm
    join public_matches m on m.match_id = pm.match_id
    window w_lh   as (partition by pm.match_id, pm.is_radiant order by pm.last_hits desc),
           w_gpm  as (partition by pm.match_id, pm.is_radiant order by pm.gold_per_min desc),
           w_xpm  as (partition by pm.match_id, pm.is_radiant order by pm.xp_per_min desc),
           w_heal as (partition by pm.match_id, pm.is_radiant order by pm.hero_healing asc)
)
select match_id, hero_id, win,
       row_number() over (partition by match_id, is_radiant order by score, gold_per_min desc) as pos
from r;

select pos,
       count(*) as n,
       round(count(*)::numeric / sum(count(*)) over (), 3) as share,
       round(avg(win::int), 4) as wr,
       round(avg(win::int) - 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(*)), 4) as ci_low,
       round(avg(win::int) + 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(*)), 4) as ci_high
from pos_all
where hero_id = 150
group by pos
order by pos;

select h.localized_name, p.pos, count(*) as n, round(avg(win::int), 3) as wr,
       round(count(*)::numeric / sum(count(*)) over (partition by h.localized_name), 3) as share
from pos_all p
join heroes h on h.id = p.hero_id
where p.hero_id in (150, 5, 26, 27, 30, 50, 87)
group by 1, 2
order by 1, 2;
