SCHEMA = {
 'FILMS': 'film_id title original_title production_year release_year release_date_vn release_date_world country genres director cast production_companies distributor budget_vnd status source_url updated_at tmdb_id'.split(),
 'BOX_OFFICE': 'snapshot_id film_id as_of revenue_period revenue_vnd tickets scope source_url captured_at'.split(),
 'UPCOMING_PROJECTS': 'project_id film_id title stage genres producer director cast_confirmed cast_negotiating estimated_budget_vnd funding_need partnership information_provider planned_release_date source_url updated_at verification_status'.split(),
 'TALENTS': 'talent_id name role notable_projects agency phone email zalo public_social_url known_by last_contact notes source_url updated_at'.split(),
 'COMPANIES': 'company_id name role source_url updated_at'.split(),
 'FILM_CREDITS': 'credit_id film_id talent_id person_name role source_url updated_at'.split(),
 'NEWS': 'news_id film_id title published_at source_url summary verification_status'.split(),
 'DOCUMENTS': 'document_id film_id filename document_date drive_url access_level notes'.split(),
 'SOURCES': 'source_id name url access_method status notes'.split(),
 'CRAWL_LOG': 'run_id started_at finished_at source status rows_written message'.split(),
 'REVIEW_QUEUE': 'review_id source source_record_id title release_date_vn director source_url captured_at status notes'.split(),
}

# Additive v1.1 schema: existing worksheet headers are unchanged.
SCHEMA.update({
 'FILM_METADATA': 'film_id runtime_minutes poster_path synopsis trailer_url vn_release_type format_hint source_url updated_at'.split(),
 'FIELD_EVIDENCE': 'evidence_id film_id field value source_url status captured_at'.split(),
 'SOURCE_IMPORT': 'import_id kind film_id title release_year field value as_of scope revenue_period source_url approval result processed_at'.split(),
 'FEED_CONFIG': 'feed_id name url enabled notes'.split(),
})

SCHEMA.update({
 'PERSON_TRACK': 'person_id name enabled checked_at notes'.split(),
 'MARKET_EVENTS': 'event_id title start_date source_url captured_at'.split(),
})

# Additive Revenue Engine v1.3.1; historical snapshot schema stays unchanged.
SCHEMA.update({
 'BOX_OFFICE_MAPPING': 'mapping_id film_id source_url status title release_date_vn director checked_at'.split(),
 'BOX_OFFICE_QUEUE': 'queue_id source_url discovered_at last_attempt next_due status attempts priority last_error'.split(),
 'BOX_OFFICE_STATE': 'state_id next_page updated_at'.split(),
 'BOX_OFFICE_LATEST': 'film_id as_of revenue_vnd scope source_url captured_at snapshot_id'.split(),
})

# v1.4.0: private evidence and cursor, not exported to public JSON.
SCHEMA.update({
 'REVENUE_EVIDENCE': 'evidence_id film_id title release_year release_date_vn director source source_url as_of revenue_vnd original_value currency fx scope revenue_period method status reason captured_at'.split(),
 'REVENUE_DISCOVERY_STATE': 'state_id url offset updated_at next_due result'.split(),
})

# v1.4.3: source-level discovery queue; not exported verbatim.
SCHEMA['FILM_DISCOVERY']='discovery_id source source_url title release_date_vn director genres runtime_minutes first_seen last_checked next_due status film_id reason country tmdb_checked_at linked_at created_at'.split()

# v1.5.0: private manual review; public export exposes only derived lifecycle state.
SCHEMA['REVENUE_LIFECYCLE']='film_id title release_date_vn snapshot_id decision final_evidence_url notes'.split()
