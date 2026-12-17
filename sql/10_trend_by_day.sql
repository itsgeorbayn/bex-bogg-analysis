with tmp as (
    select to_timestamp(start_time)::date as date,
        count(match_id) as overall, 
        count(*) filter (where 150 = any(radiant_team || dire_team)) as with_bex,
        count(*) filter (where 150 = any(radiant_team || dire_team) and (radiant_win = (150 = any(radiant_team)))) as won_with_bex
    from public_matches
    where start_time >= 1796854271
    and lobby_type = 7
    group by to_timestamp(start_time)::date
),
tmp2 as (
    select date, overall, with_bex, won_with_bex, with_bex::numeric / overall as proportion, won_with_bex::numeric / with_bex as wr
    from tmp
),
cte as (
    select *,
        wr - 1.96 * sqrt(wr * (1 - wr) / with_bex) as ci_low,
        wr + 1.96 * sqrt(wr * (1 - wr) / with_bex) as ci_high,
        row_number() over (order by date) as rn,
        count(*) over () as total_count
    from tmp2
)
select date, overall, with_bex, won_with_bex, proportion, wr, ci_low, ci_high from cte
where rn > 1 and rn < total_count
