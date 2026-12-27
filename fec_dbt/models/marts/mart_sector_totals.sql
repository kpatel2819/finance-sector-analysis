with by_sector as (

    select
        race_id,
        candidate_id,
        sector,
        count(*) as num_contributions,
        sum(contribution_receipt_amount) as total_amount
    from {{ ref('int_contributions_by_sector') }}
    group by 1, 2, 3

)

select
    races.race_name,
    races.cycle,
    races.candidate_name,
    by_sector.race_id,
    by_sector.candidate_id,
    by_sector.sector,
    by_sector.num_contributions,
    by_sector.total_amount
from by_sector
left join {{ ref('races') }} as races
    on races.race_id = by_sector.race_id
    and races.candidate_id = by_sector.candidate_id
