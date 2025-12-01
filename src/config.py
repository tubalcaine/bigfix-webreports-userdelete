"""
Configuration management for Web Reports User Deletion Tool.
Handles JSON configuration files with CLI override support.
"""

import json
import os
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class Config:
    """Configuration manager for the application."""

    DEFAULT_CONFIG_PATH = "./config.json"

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration.

        Args:
            config_path: Path to JSON config file. Defaults to ./config.json
        """
        self.config_path = config_path or self.DEFAULT_CONFIG_PATH
        self.config_data: Dict[str, Any] = {}
        self.load_config()

    def load_config(self):
        """Load configuration from JSON file if it exists."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    self.config_data = json.load(f)
                logger.info(f"Loaded configuration from: {self.config_path}")
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON in config file {self.config_path}: {e}")
                raise
            except Exception as e:
                logger.error(f"Failed to load config file {self.config_path}: {e}")
                raise
        else:
            logger.debug(
                f"Config file not found: {self.config_path} (will use CLI args or defaults)"
            )

    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value.

        Args:
            key: Configuration key (supports dot notation for nested keys)
            default: Default value if key not found

        Returns:
            Configuration value or default
        """
        keys = key.split(".")
        value = self.config_data

        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        return value

    def get_db2_connection_string(self) -> Optional[str]:
        """Build DB2 connection string from config."""
        db2_config = self.config_data.get("db2", {})

        if not db2_config:
            return None

        database = db2_config.get("database")
        hostname = db2_config.get("hostname")
        port = db2_config.get("port")
        username = db2_config.get("username")
        password = db2_config.get("password")

        if not all([database, hostname, port, username, password]):
            return None

        return f"DATABASE={database};HOSTNAME={hostname};PORT={port};PROTOCOL=TCPIP;UID={username};PWD={password}"

    def get_mssql_connection_string(self) -> Optional[str]:
        """Build SQL Server connection string from config."""
        mssql_config = self.config_data.get("mssql", {})

        if not mssql_config:
            return None

        driver = mssql_config.get("driver")
        server = mssql_config.get("server")
        database = mssql_config.get("database")
        username = mssql_config.get("username")
        password = mssql_config.get("password")

        if not all([driver, server, database, username, password]):
            return None

        return f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};UID={username};PWD={password}"

    def get_connection_string(self, db_type: str) -> Optional[str]:
        """
        Get connection string for specified database type.

        Args:
            db_type: 'db2' or 'mssql'

        Returns:
            Connection string or None
        """
        if db_type == "db2":
            return self.get_db2_connection_string()
        elif db_type in ("mssql", "sqlserver"):
            return self.get_mssql_connection_string()
        return None


def merge_config_with_args(config: Config, args) -> Dict[str, Any]:
    """
    Merge configuration file with command line arguments.
    CLI arguments take precedence over config file values.

    Args:
        config: Config object
        args: Parsed command line arguments

    Returns:
        Dictionary with merged configuration
    """
    result = {}

    # Database type (CLI only, required)
    result["db_type"] = args.db_type

    # Connection string - CLI overrides config
    if args.connection_string:
        result["connection_string"] = args.connection_string
    else:
        result["connection_string"] = config.get_connection_string(args.db_type)

    # If no connection string from either source, try building from individual CLI args
    if not result["connection_string"] and args.db_type:
        if (
            args.db_type == "db2"
            and args.db2_database
            and args.db2_hostname
            and args.db2_username
        ):
            result["connection_string"] = (
                f"DATABASE={args.db2_database};"
                f"HOSTNAME={args.db2_hostname};"
                f"PORT={args.db2_port};"
                f"PROTOCOL=TCPIP;"
                f"UID={args.db2_username};"
                f"PWD={args.db2_password}"
            )
        elif (
            args.db_type == "mssql"
            and args.mssql_database
            and args.mssql_server
            and args.mssql_username
        ):
            result["connection_string"] = (
                f"DRIVER={{{args.mssql_driver}}};"
                f"SERVER={args.mssql_server};"
                f"DATABASE={args.mssql_database};"
                f"UID={args.mssql_username};"
                f"PWD={args.mssql_password}"
            )

    # User arguments
    result["from_user"] = args.from_user
    result["to_user"] = args.to_user
    result["delete"] = args.delete
    result["dry_run"] = args.dry_run
    result["verbose"] = args.verbose

    return result
