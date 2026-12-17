with hero_matches as (
    select
        r.hero,
        (m.start_time - r.anchor) / 3600 as hour,
        case
            when r.hero_id in (m.r1, m.r2, m.r3, m.r4, m.r5) then m.radiant_win
            else 1 - m.radiant_win
        end as won
    from releases r
    join matches m
      on m.window = r.window
     and m.start_time >= r.anchor
     and m.start_time < r.anchor + 50 * 3600
    where m.lobby_type = :lobby_type
      and m.leavers = 0
      and r.hero_id in (m.r1, m.r2, m.r3, m.r4, m.r5, m.d1, m.d2, m.d3, m.d4, m.d5)
),
cte as (
    select
        hero,
        hour,
        count(*) as all_matches,
        1.0 * sum(won) / count(*) as wr
    from hero_matches
    group by hero, hour
)
select *,
    wr - 1.96 * sqrt(wr * (1 - wr) / all_matches) as ci_low,
    wr + 1.96 * sqrt(wr * (1 - wr) / all_matches) as ci_high
from cte
order by hero, hour
