with totals as (

    select
        race_id,
        candidate_id,
        count(*) as num_contributions,
        sum(contribution_receipt_amount) as total_raised
    from {{ ref('stg_contributions') }}
    group by 1, 2

)

select
    races.race_id,
    races.race_name,
    races.cycle,
    races.candidate_id,
    races.candidate_name,
    positions.party,
    positions.key_issues,
    positions.notes as position_notes,
    coalesce(totals.num_contributions, 0) as num_contributions,
    coalesce(totals.total_raised, 0) as total_raised
from {{ ref('races') }} as races
left join {{ ref('candidate_positions') }} as positions
    on positions.candidate_id = races.candidate_id
left join totals
    on totals.race_id = races.race_id
    and totals.candidate_id = races.candidate_id
