with tmp as (
    select date_trunc('hour', to_timestamp(pm.start_time)) as hour, sum(
        case when (
            (pm.radiant_win = true and h.hero_id = any(pm.radiant_team))
            or
            (pm.radiant_win = false and h.hero_id = any(pm.dire_team))
        ) then 1 else 0 end) as won_matches, count(*) as all_matches
    from public_matches pm
    cross join (
        select max(id) as hero_id
        from heroes
        where name = 'npc_dota_hero_bex'
    ) h
    where date_trunc('hour', to_timestamp(pm.start_time)) != date_trunc('hour', now())
      and pm.start_time >= 1796854271
      and pm.lobby_type = 7
      and h.hero_id = any(radiant_team || dire_team)
    group by date_trunc('hour', to_timestamp(pm.start_time))
),
cte as (
    select
        hour,
        all_matches,
        1.0 * won_matches / all_matches as wr
    from tmp
)
select *,
    wr - (1.96 * sqrt(wr * (1 - wr) / all_matches)) as ci_low,
    wr + (1.96 * sqrt(wr * (1 - wr) / all_matches)) as ci_high
from cte
order by hour
