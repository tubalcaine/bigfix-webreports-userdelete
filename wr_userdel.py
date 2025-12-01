#!/usr/bin/env python3
"""
Web Reports User Deletion Tool

A CLI tool for safely deleting web reports users and reassigning their content.
Supports both IBM DB2 (Linux) and Microsoft SQL Server (Windows) databases.
"""

import argparse
import sys
import logging
from typing import Optional

from src.db_adapter import create_adapter, DatabaseAdapter
from src.config import Config, merge_config_with_args


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Web Reports User Deletion and Content Reassignment Tool",
        epilog="Example: %(prog)s --db-type db2 --from-user john.doe --to-user jane.smith --delete",
    )

    # Configuration file
    parser.add_argument(
        "-c",
        "--config",
        dest="config",
        help="Path to JSON configuration file (default: ./config.json)",
    )

    # Database type
    parser.add_argument(
        "--db-type",
        dest="db_type",
        choices=["db2", "mssql"],
        help="Database type: db2 or mssql (required unless --gui is used)",
    )

    # User arguments
    parser.add_argument(
        "--from-user",
        dest="from_user",
        help="Login name of the user whose content will be reassigned (required)",
    )

    parser.add_argument(
        "--to-user",
        dest="to_user",
        help="Login name of the user who will receive the content (required unless --gui is used)",
    )

    parser.add_argument(
        "--delete",
        action="store_true",
        help="Delete the source user after reassignment (optional)",
    )

    # Operation modes
    parser.add_argument(
        "--gui", action="store_true", help="Launch GUI mode instead of CLI mode"
    )

    parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Perform a dry run without making any changes",
    )

    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable verbose logging"
    )

    # Connection string (overrides all other connection settings)
    parser.add_argument(
        "--connection-string",
        dest="connection_string",
        help="Database connection string (overrides config file and individual connection options)",
    )

    # DB2 connection options (individual settings)
    db2_group = parser.add_argument_group("DB2 connection options")
    db2_group.add_argument(
        "--db2-database",
        dest="db2_database",
        help="DB2 database name (default: BESREPOR)",
    )
    db2_group.add_argument(
        "--db2-hostname", dest="db2_hostname", help="DB2 hostname (default: localhost)"
    )
    db2_group.add_argument(
        "--db2-port", dest="db2_port", default="50000", help="DB2 port (default: 50000)"
    )
    db2_group.add_argument("--db2-username", dest="db2_username", help="DB2 username")
    db2_group.add_argument("--db2-password", dest="db2_password", help="DB2 password")

    # SQL Server connection options (individual settings)
    mssql_group = parser.add_argument_group("SQL Server connection options")
    mssql_group.add_argument(
        "--mssql-driver",
        dest="mssql_driver",
        default="ODBC Driver 17 for SQL Server",
        help="SQL Server ODBC driver (default: ODBC Driver 17 for SQL Server)",
    )
    mssql_group.add_argument(
        "--mssql-server",
        dest="mssql_server",
        help="SQL Server hostname/instance (default: localhost)",
    )
    mssql_group.add_argument(
        "--mssql-database",
        dest="mssql_database",
        help="SQL Server database name (default: BESReporting)",
    )
    mssql_group.add_argument(
        "--mssql-username", dest="mssql_username", help="SQL Server username"
    )
    mssql_group.add_argument(
        "--mssql-password", dest="mssql_password", help="SQL Server password"
    )

    args = parser.parse_args()

    # Validate arguments
    if not args.gui:
        if not args.db_type:
            parser.error("--db-type is required unless --gui is used")
        if not args.from_user:
            parser.error("--from-user is required")
        if not args.to_user:
            parser.error("--to-user is required unless --gui is used")

    return args


def get_connection_string(config: Config, merged_config: dict) -> str:
    """
    Get database connection string from merged configuration.

    Returns:
        Connection string

    Raises:
        SystemExit if no valid connection string can be built
    """
    conn_str = merged_config.get("connection_string")

    if not conn_str:
        logger.error("No database connection string found.")
        logger.error("Either:")
        logger.error("  1. Provide --connection-string argument")
        logger.error("  2. Add connection details to config.json")
        logger.error("  3. Use individual --db2-* or --mssql-* arguments")
        sys.exit(1)

    return conn_str


def validate_users(db: DatabaseAdapter, from_user: str, to_user: str) -> tuple:
    """
    Validate that both users exist in the database.

    Returns:
        Tuple of (from_user_info, to_user_info)
    """
    logger.info(f"Validating user: {from_user}")
    from_user_info = db.get_user_by_loginname(from_user)
    if not from_user_info:
        logger.error(f"Source user not found: {from_user}")
        sys.exit(1)

    logger.info(f"Validating user: {to_user}")
    to_user_info = db.get_user_by_loginname(to_user)
    if not to_user_info:
        logger.error(f"Destination user not found: {to_user}")
        sys.exit(1)

    logger.info(
        f"Source user: {from_user_info['LOGINNAME']} (ID: {from_user_info['USERID']})"
    )
    logger.info(
        f"Destination user: {to_user_info['LOGINNAME']} (ID: {to_user_info['USERID']})"
    )

    return from_user_info, to_user_info


def perform_reassignment(
    db: DatabaseAdapter,
    from_user_info: dict,
    to_user_info: dict,
    delete_user: bool,
    dry_run: bool = False,
) -> bool:
    """
    Perform the content reassignment and optional user deletion.

    Returns:
        True if successful, False otherwise
    """
    from_userid = from_user_info["USERID"]
    to_userid = to_user_info["USERID"]
    from_loginname = from_user_info["LOGINNAME"]
    to_loginname = to_user_info["LOGINNAME"]

    try:
        if dry_run:
            logger.info("DRY RUN MODE - No changes will be made")
            logger.info(
                f"Would reassign content from {from_loginname} (ID: {from_userid}) to {to_loginname} (ID: {to_userid})"
            )
            if delete_user:
                logger.info(f"Would delete user {from_loginname} (ID: {from_userid})")
            return True

        # Begin transaction
        db.begin_transaction()

        # Reassign content
        logger.info("=" * 60)
        logger.info("Starting content reassignment...")
        logger.info("=" * 60)

        updates = db.reassign_user_content(
            from_userid, to_userid, from_loginname, to_loginname
        )

        if updates:
            logger.info("\nContent reassignment summary:")
            total_rows = 0
            for table, count in updates.items():
                logger.info(f"  {table}: {count} rows")
                total_rows += count
            logger.info(f"\nTotal rows updated: {total_rows}")
        else:
            logger.info("No content found for reassignment")

        # Delete user if requested
        if delete_user:
            logger.info("\n" + "=" * 60)
            logger.info("Deleting source user...")
            logger.info("=" * 60)

            deletions = db.delete_user(from_userid)

            logger.info("\nUser deletion summary:")
            for table, count in deletions.items():
                logger.info(f"  {table}: {count} rows")

        # Commit transaction
        db.commit()

        logger.info("\n" + "=" * 60)
        logger.info("Operation completed successfully!")
        logger.info("=" * 60)

        return True

    except Exception as e:
        logger.error(f"\nOperation failed: {e}")
        logger.error("Rolling back transaction...")
        db.rollback()
        return False


def main():
    """Main entry point for CLI mode."""
    args = parse_arguments()

    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Launch GUI if requested
    if args.gui:
        from src.gui import launch_gui

        launch_gui(args.from_user, args.config)
        return

    # Load configuration
    config = Config(args.config)

    # Merge config file with CLI arguments (CLI takes precedence)
    merged_config = merge_config_with_args(config, args)

    # Get connection string
    connection_string = get_connection_string(config, merged_config)

    # Create database adapter
    logger.info(f"Initializing {merged_config['db_type'].upper()} database adapter...")
    db = create_adapter(merged_config["db_type"], connection_string)

    try:
        # Connect to database
        db.connect()

        # Validate users
        from_user_info, to_user_info = validate_users(
            db, merged_config["from_user"], merged_config["to_user"]
        )

        # Confirm operation with user
        if not merged_config["dry_run"]:
            print("\n" + "=" * 60)
            print("OPERATION SUMMARY")
            print("=" * 60)
            print(f"Database Type:      {merged_config['db_type'].upper()}")
            print(
                f"Source User:        {from_user_info['LOGINNAME']} (ID: {from_user_info['USERID']})"
            )
            print(
                f"Destination User:   {to_user_info['LOGINNAME']} (ID: {to_user_info['USERID']})"
            )
            print(f"Delete Source User: {'YES' if merged_config['delete'] else 'NO'}")
            print("=" * 60)
            print("\nThis operation will reassign ALL content from the source user")
            print("to the destination user. This includes:")
            print("  - Reports (created and edited)")
            print("  - Scheduled activities")
            print("  - Saved filters")
            print("  - Role assignments")
            print("  - User preferences and settings")
            print("  - Email contacts")
            print("  - Active sessions")
            print("  - Favorite reports")

            if merged_config["delete"]:
                print(
                    "\nThe source user will be PERMANENTLY DELETED after reassignment!"
                )

            print("\n" + "=" * 60)

            response = input("\nDo you want to proceed? (yes/no): ").strip().lower()
            if response not in ("yes", "y"):
                logger.info("Operation cancelled by user")
                return

        # Perform reassignment
        success = perform_reassignment(
            db,
            from_user_info,
            to_user_info,
            merged_config["delete"],
            merged_config["dry_run"],
        )

        # Exit with appropriate code
        sys.exit(0 if success else 1)

    except KeyboardInterrupt:
        logger.info("\nOperation cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=merged_config["verbose"])
        sys.exit(1)
    finally:
        # Disconnect from database
        db.disconnect()


if __name__ == "__main__":
    main()
