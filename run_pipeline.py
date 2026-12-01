
import logging
import json
import argparse
from datetime import datetime, timezone

from src.config import DATA_DIR, RAW_DIR

from src.extract.usgs_extractor import extract_usgs
from src.extract.geonames_extractor import extract_geonames

from src.transform.profiler import run_profiling
from src.transform.staging import run_staging
from src.quality.validator import run_validation
from src.transform.spatial_join import run_spatial_join
from src.load.loader import load_warehouse


def setup_logging():
    log_dir = DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(
                log_dir / "pipeline.log",
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ]
    )


def main(skip_extract=False):
    setup_logging()
    logger = logging.getLogger(__name__)

    start_time = datetime.now(timezone.utc)

    logger.info("Pipeline started")

    try:

        # Phase 1: Extraction
        if not skip_extract:

            logger.info("Starting USGS extraction")
            usgs_manifest = extract_usgs()

            logger.info("Starting GeoNames extraction")
            geonames_manifest = extract_geonames()

            manifest = {
                "extracted_at": start_time.isoformat(),
                "sources": usgs_manifest + geonames_manifest
            }

            (RAW_DIR / "manifest.json").write_text(
                json.dumps(manifest, indent=4),
                encoding="utf-8"
            )

            logger.info("Extraction phase completed")

        else:
            logger.info(
                "Extraction skipped. Using existing raw data."
            )

        # Phase 2: Data profiling
        logger.info("Starting data profiling")
        run_profiling()

        # Phase 3: Staging
        logger.info("Starting staging")
        usgs, geonames = run_staging()

        # Phase 4: Data quality
        logger.info("Starting data-quality validation")

        valid_usgs, valid_geonames = run_validation(
            usgs, geonames
        )

        # Phase 5: Spatial join
        logger.info("Starting spatial join")

        joined = run_spatial_join(
            valid_usgs, valid_geonames
        )

        logger.info(
            "Final enriched earthquake records: %s",
            len(joined)
        )

        # Warehouse loading will be added next
                # Phase 6: Warehouse loading
        logger.info("Starting warehouse loading")

        warehouse_summary = load_warehouse()

        logger.info(
            "Warehouse fact records: %s",
            warehouse_summary["table_counts"]["fact_earthquake"]
        )

        logger.info("Warehouse loading phase completed")

        end_time = datetime.now(timezone.utc)

        duration = (
            end_time - start_time
        ).total_seconds()

        logger.info(
            "Duration: %.2f seconds",
            duration
        )

        logger.info("Pipeline completed successfully")

    except Exception:
        logger.exception("Pipeline failed")
        raise


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="DSC620 Earthquake Data Pipeline"
    )

    parser.add_argument(
        "--skip-extract",
        action="store_true",
        help="Use existing raw files without downloading again."
    )

    args = parser.parse_args()

    main(skip_extract=args.skip_extract)
