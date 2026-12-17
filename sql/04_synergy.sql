with bex as (
    select pm.match_id,
           pm.is_radiant,
           (pm.is_radiant = m.radiant_win) as win
    from player_matches pm
    join public_matches m on m.match_id = pm.match_id
    where pm.hero_id = 150
),
base as (
    select avg(win::int) as wr
    from bex
),
allies as (
    select a.hero_id, b.win
    from bex b
    join player_matches a
      on b.match_id = a.match_id
    where a.hero_id != 150
      and a.is_radiant = b.is_radiant
),
stats as (
    select hero_id,
           count(*) as n,
           1.0 * sum(win::int) / count(*) as wr
    from allies
    group by hero_id
    having count(*) >= 1000
),
without_bex as (
    select radiant_team, dire_team, radiant_win from public_matches pm
    where 150 != all(radiant_team || dire_team)
),
without_bex_unnested as (
    select unnest(radiant_team) as hero_id, radiant_win as won from without_bex
    union all
    select unnest(dire_team) as hero_id, not radiant_win as won from without_bex
),
without_bex_stats as (
    select hero_id, 1.0 * sum(won::int) / count(*) as wr, count(*) as n
    from without_bex_unnested
    group by hero_id
)
select h.localized_name,
       s.n as with_count,
       w.n as without_count,
       round(s.wr, 4) as wr_with_bex,
       round(w.wr, 4) as wr_without_bex,
       round(s.wr - 1.96 * sqrt(s.wr * (1 - s.wr) / s.n), 4) as ci_low,
       round(s.wr + 1.96 * sqrt(s.wr * (1 - s.wr) / s.n), 4) as ci_high,
       round(s.wr - w.wr, 4) as wr_diff,
       round((s.wr - w.wr) - 1.96 * sqrt(s.wr * (1 - s.wr) / s.n + w.wr * (1 - w.wr) / w.n), 4) as diff_low,
       round((s.wr - w.wr) + 1.96 * sqrt(s.wr * (1 - s.wr) / s.n + w.wr * (1 - w.wr) / w.n), 4) as diff_high
from stats s
join heroes h on h.id = s.hero_id
join without_bex_stats w on w.hero_id = s.hero_id
cross join base b
order by s.wr - w.wr desc
