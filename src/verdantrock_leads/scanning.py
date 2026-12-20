"""Administrative-boundary grid scans with durable tile state and safe replay."""
import hashlib
import json
from .multi_source.policy import require_central, require_fields
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from shapely.geometry import box
from shapely.ops import unary_union
from shapely import wkt
from sqlalchemy import select
from sqlalchemy.orm import Session
from .classifier import classify, is_review_candidate
from .config import Config
from .geo import Boundary, fetch_boundary
from .models import ScanJob, ScanTile, utcnow
from .providers import OvertureAdapter, ProviderAdapter
from .rules import rule_hash
from .storage import add_review, make_engine, persist, record_assessment


@dataclass(frozen=True)
class TileSpec:
    col: int
    row: int
    bbox: tuple[float, float, float, float]


def build_tiles(boundary: Boundary, grid_size: int) -> list[TileSpec]:
    west, south, east, north = boundary.bbox
    tiles = []
    for row in range(grid_size):
        for col in range(grid_size):
            tile = (west + (east - west) * col / grid_size,
                    south + (north - south) * row / grid_size,
                    west + (east - west) * (col + 1) / grid_size,
                    south + (north - south) * (row + 1) / grid_size)
            if boundary.geometry.intersection(box(*tile)).area > 0:
                tiles.append(TileSpec(col=col, row=row, bbox=tile))
    return tiles


def owns_point(spec: TileSpec, longitude: float, latitude: float, grid_size: int) -> bool:
    west, south, east, north = spec.bbox
    x_ok = west <= longitude <= east if spec.col == grid_size - 1 else west <= longitude < east
    y_ok = south <= latitude <= north if spec.row == grid_size - 1 else south <= latitude < north
    return x_ok and y_ok


def _job_key(country: str, region: str, release: str, boundary_id: str,
             grid_size: int, rules: str) -> str:
    payload = json.dumps([country, region, release, boundary_id, grid_size, rules], ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def coverage_report(session: Session, job: ScanJob) -> dict:
    tiles = session.scalars(select(ScanTile).where(ScanTile.job_id == job.id)
                            .order_by(ScanTile.row, ScanTile.col)).all()
    polygon = wkt.loads(job.boundary_wkt)
    completed = [polygon.intersection(box(*json.loads(tile.bbox_json))) for tile in tiles
                 if tile.status == "completed"]
    completed_area = unary_union(completed).area if completed else 0.0
    return {"job_id": job.id, "status": job.status, "country_code": job.country_code,
            "region": job.region, "source_version": job.source_version,
            "started_at": job.created_at.isoformat(), "updated_at": job.updated_at.isoformat(),
            "boundary_id": job.boundary_id, "boundary_license": job.boundary_license,
            "rule_hash": job.rule_hash, "grid_size": job.grid_size,
            "completed_polygon_fraction": round(completed_area / polygon.area, 6) if polygon.area else 0,
            "tile_count": len(tiles), "completed_tiles": sum(tile.status == "completed" for tile in tiles),
            "scanned_latest_tile_attempts": sum(tile.scanned for tile in tiles),
            "inside_latest_tile_attempts": sum(tile.inside for tile in tiles),
            "candidates_latest_tile_attempts": sum(tile.matched for tile in tiles),
            "new_companies_latest_tile_attempts": sum(tile.new_companies for tile in tiles),
            "duplicate_records_latest_tile_attempts": sum(tile.duplicates for tile in tiles),
            "review_items_latest_tile_attempts": sum(tile.reviews for tile in tiles),
            "excluded_latest_tile_attempts": sum(tile.excluded for tile in tiles),
            "errors_latest_tile_attempts": sum(tile.errors for tile in tiles),
            "decoded_bytes_latest_tile_attempts": sum(tile.decoded_bytes for tile in tiles),
            "tiles": [{"col": tile.col, "row": tile.row, "bbox": json.loads(tile.bbox_json),
                       "status": tile.status, "attempts": tile.attempts,
                       "scanned": tile.scanned, "inside": tile.inside, "matched": tile.matched,
                       "new_companies": tile.new_companies, "duplicates": tile.duplicates,
                       "reviews": tile.reviews, "excluded": tile.excluded,
                       "errors": tile.errors, "decoded_bytes": tile.decoded_bytes,
                       "last_error": tile.last_error} for tile in tiles],
            "unfinished_ranges": [json.loads(tile.bbox_json) for tile in tiles if tile.status != "completed"]}


def scan_region(config: Config, country_code: str, region_name: str, *, grid_size: int | None = None,
                max_tiles: int | None = None, max_scan_per_tile: int = 60000,
                max_read_mb: int | None = None, resume: bool = False,
                provider: ProviderAdapter | None = None,
                resume_job_id: str | None = None) -> dict:
    from .multi_source.types import ProviderError
    if provider is None or isinstance(provider,OvertureAdapter):
        raise ProviderError('worker_execution_required')
    from .multi_source.service import database_path,require_offline_database
    require_offline_database(database_path(config))
    requested_grid_size = grid_size
    grid_size = grid_size or config.search_rules.grid_size
    max_read_mb = max_read_mb or config.search_rules.max_download_mb
    if not (1 <= grid_size <= 8 and 1 <= max_scan_per_tile <= 1_000_000 and
            1 <= max_read_mb <= 4096 and (max_tiles is None or max_tiles >= 1)):
        raise ValueError("Invalid spatial scan limits")
    country = config.country(country_code)
    region = config.region(country_code, region_name)
    digest = rule_hash(config)
    engine = make_engine(config.app.database_url)
    if resume_job_id:
        with Session(engine) as session:
            job = session.get(ScanJob, resume_job_id)
            if not job or job.country_code != country_code or job.region.casefold() != region_name.casefold():
                raise ValueError("Resume job not found for this country and region")
            if job.rule_hash != digest:
                raise ValueError("Rules changed; restore the original rules before resuming this job")
            if requested_grid_size is not None and grid_size != job.grid_size:
                raise ValueError(f"Grid size differs from job: {job.grid_size}")
            grid_size = job.grid_size
            boundary = Boundary(wkt.loads(job.boundary_wkt), job.boundary_url,
                                job.boundary_license, job.boundary_id)
            release = job.source_version
            job_id = job.id
        provider = provider or OvertureAdapter(config.app.request_timeout_seconds,
                                                config.app.user_agent, release=release)
        resume = True
    else:
        boundary = fetch_boundary(country, region, config.app.request_timeout_seconds, config.app.user_agent)
        provider = provider or OvertureAdapter(config.app.request_timeout_seconds, config.app.user_agent)
        release = provider.version()
        key = _job_key(country_code, region_name, release, boundary.boundary_id, grid_size, digest)
        with Session(engine) as session, session.begin():
            job = session.scalar(select(ScanJob).where(ScanJob.job_key == key))
            if job and not resume:
                raise ValueError(f"Existing scan job {job.id}; use --resume to skip completed tiles")
            if job is None:
                job = ScanJob(job_key=key, country_code=country_code, region=region_name,
                              source_version=release, boundary_id=boundary.boundary_id,
                              boundary_license=boundary.license, boundary_url=boundary.source_url,
                              boundary_wkt=boundary.geometry.wkt, rule_hash=digest,
                              grid_size=grid_size, status="pending")
                session.add(job)
                session.flush()
                for spec in build_tiles(boundary, grid_size):
                    session.add(ScanTile(job_id=job.id, col=spec.col, row=spec.row,
                                         bbox_json=json.dumps(spec.bbox), status="pending"))
            job_id = job.id
    Path(config.app.log_dir).mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"verdantrock.scan.{job_id}")
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(Path(config.app.log_dir) / f"scan-{job_id}.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    started_clock = time.monotonic()
    logger.info("job_start job_id=%s country=%s region=%s source=Overture release=%s boundary=%s grid=%s",
                job_id, country_code, region_name, release, boundary.boundary_id, grid_size)
    attempted = 0
    try:
        with Session(engine) as session:
            candidates = session.scalars(select(ScanTile).where(ScanTile.job_id == job_id)
                                         .order_by(ScanTile.row, ScanTile.col)).all()
            tile_ids = [tile.id for tile in candidates if tile.status != "completed"]
        for tile_id in tile_ids:
            if max_tiles is not None and attempted >= max_tiles:
                break
            attempted += 1
            with Session(engine) as session, session.begin():
                tile = session.get(ScanTile, tile_id)
                tile.status = "running"
                tile.attempts += 1
                tile.started_at = utcnow()
                tile.last_error = None
                tile.scanned = tile.inside = tile.matched = tile.new_companies = 0
                tile.duplicates = tile.reviews = tile.excluded = tile.errors = tile.decoded_bytes = 0
                spec = TileSpec(tile.col, tile.row, tuple(json.loads(tile.bbox_json)))
            logger.info("tile_start col=%s row=%s bbox=%s", spec.col, spec.row, spec.bbox)
            counts = {key: 0 for key in ("inside", "matched", "new_companies", "duplicates", "reviews", "excluded", "errors")}
            status = "failed"
            error = None
            try:
                for record in provider.iter_places(spec.bbox, country_code, region_name,
                                                   max_scan_per_tile, config.search_rules.batch_size,
                                                   max_read_mb):
                    require_central(record.source_provider)
                    if config.provider_field_policies is not None:
                        require_fields(record.source_provider,set(record.model_dump()),"log",config.provider_field_policies)
                        require_fields(record.source_provider,set(record.model_dump()),"central",config.provider_field_policies)
                    if not owns_point(spec, record.longitude, record.latitude, grid_size):
                        continue
                    if not boundary.contains(record.longitude, record.latitude):
                        continue
                    counts["inside"] += 1
                    try:
                        match = classify(record, config.industries, config.scoring,
                                         config.taxonomy_map, config.roles)
                        if match.status == "excluded":
                            with Session(engine) as session, session.begin():
                                record_assessment(session, record, match, digest)
                            counts["excluded"] += 1
                            logger.info("industry_excluded source_record_id=%s name=%s evidence=%s",
                                        record.source_record_id, record.company_name, match.evidence)
                            continue
                        if not is_review_candidate(match,config.search_rules.review_candidate_min_score):
                            continue
                        counts["matched"] += 1
                        with Session(engine) as session, session.begin():
                            record_assessment(session, record, match, digest)
                            if match.match_score < config.search_rules.review_min_score:
                                if add_review(session, record, "possible industry match; weak evidence", match.evidence):
                                    counts["reviews"] += 1
                            else:
                                outcome = persist(session, record, match)
                                if outcome == "new": counts["new_companies"] += 1
                                elif outcome == "duplicate": counts["duplicates"] += 1
                                elif outcome == "review": counts["reviews"] += 1
                                if outcome in ("new", "updated"):
                                    if add_review(session, record, "industry relevance requires human confirmation", match.evidence):
                                        counts["reviews"] += 1
                    except Exception:
                        counts["errors"] += 1
                        logger.exception("record_error source_record_id=%s", record.source_record_id)
                status = "completed" if getattr(provider, "exhausted", False) else "partial"
                if status == "partial":
                    error = "Read limit reached or provider stopped before exhaustion; tile coverage is unproven"
            except KeyboardInterrupt:
                status = "interrupted"
                error = "User interrupted tile; safe to replay with --resume"
            except Exception as exc:
                status = "failed"
                error = f"{type(exc).__name__}: {exc}"
                logger.exception("tile_failed col=%s row=%s", spec.col, spec.row)
            finally:
                with Session(engine) as session, session.begin():
                    tile = session.get(ScanTile, tile_id)
                    tile.status = status
                    tile.scanned = getattr(provider, "scanned_records", 0)
                    tile.inside = counts["inside"]
                    tile.matched = counts["matched"]
                    tile.new_companies = counts["new_companies"]
                    tile.duplicates = counts["duplicates"]
                    tile.reviews = counts["reviews"]
                    tile.excluded = counts["excluded"]
                    tile.errors = counts["errors"] + getattr(provider, "invalid_records", 0)
                    tile.decoded_bytes = getattr(provider, "decoded_bytes", 0)
                    tile.last_error = error
                    tile.ended_at = utcnow()
                logger.info("tile_end col=%s row=%s status=%s scanned=%s inside=%s matched=%s error=%s",
                            spec.col, spec.row, status, getattr(provider, "scanned_records", 0),
                            counts["inside"], counts["matched"], error)
            if status == "interrupted":
                break
        with Session(engine) as session, session.begin():
            job = session.get(ScanJob, job_id)
            tile_statuses = session.scalars(select(ScanTile.status).where(ScanTile.job_id == job_id)).all()
            job.status = ("completed" if tile_statuses and all(value == "completed" for value in tile_statuses)
                          else "partial")
            job.updated_at = utcnow()
        with Session(engine) as session:
            report = coverage_report(session, session.get(ScanJob, job_id))
        logger.info("job_end status=%s completed=%s/%s polygon_fraction=%s duration_seconds=%.3f",
                    report["status"], report["completed_tiles"], report["tile_count"],
                    report["completed_polygon_fraction"], time.monotonic() - started_clock)
        return report
    finally:
        logger.removeHandler(handler)
        handler.close()


def load_coverage(config: Config, job_id: str) -> dict:
    engine = make_engine(config.app.database_url)
    with Session(engine) as session:
        job = session.get(ScanJob, job_id)
        if job is None:
            raise ValueError(f"Scan job not found: {job_id}")
        return coverage_report(session, job)
