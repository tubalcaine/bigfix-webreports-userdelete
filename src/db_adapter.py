"""
Database abstraction layer for Web Reports user deletion tool.
Supports both IBM DB2 and Microsoft SQL Server databases.
"""

from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any, Tuple
import logging

logger = logging.getLogger(__name__)


class DatabaseAdapter(ABC):
    """Abstract base class for database adapters."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.connection = None
        self.cursor = None

    @abstractmethod
    def connect(self) -> None:
        """Establish database connection."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close database connection."""
        pass

    @abstractmethod
    def execute_query(
        self, query: str, params: Optional[tuple] = None
    ) -> List[Dict[str, Any]]:
        """Execute a SELECT query and return results."""
        pass

    @abstractmethod
    def execute_update(self, query: str, params: Optional[tuple] = None) -> int:
        """Execute an INSERT/UPDATE/DELETE query and return rows affected."""
        pass

    @abstractmethod
    def begin_transaction(self) -> None:
        """Begin a transaction."""
        pass

    @abstractmethod
    def commit(self) -> None:
        """Commit the current transaction."""
        pass

    @abstractmethod
    def rollback(self) -> None:
        """Rollback the current transaction."""
        pass

    def get_user_by_loginname(self, loginname: str) -> Optional[Dict[str, Any]]:
        """Get user information by login name."""
        query = self._get_user_query()
        results = self.execute_query(query, (loginname,))
        return results[0] if results else None

    @abstractmethod
    def _get_user_query(self) -> str:
        """Get the SQL query for retrieving user by loginname."""
        pass

    def get_all_users(self) -> List[Dict[str, Any]]:
        """Get all users for display in GUI."""
        query = self._get_all_users_query()
        return self.execute_query(query)

    @abstractmethod
    def _get_all_users_query(self) -> str:
        """Get the SQL query for retrieving all users."""
        pass

    def reassign_user_content(
        self, from_userid: int, to_userid: int, from_loginname: str, to_loginname: str
    ) -> Dict[str, int]:
        """
        Reassign all content from one user to another.
        Returns a dict with table names and row counts updated.
        """
        updates = {}

        # Get database-specific column names
        col_names = self._get_column_names()

        # Update tables with USERID references
        userid_tables = [
            ("USER_EMAILS", col_names["userid"]),
            ("USER_DEFAULT_MISC", col_names["userid"]),
            ("SESSION", col_names["userid"]),
            ("SCHEDULED_ACTIVITY", col_names["userid"]),
            ("FAVORITE_WEBREPORTS", col_names["userid"]),
            ("ROLE_USER_ASSIGNMENTS", col_names["userid"]),
        ]

        for table, column in userid_tables:
            query = self._get_update_query(table, column)
            rows = self.execute_update(query, (to_userid, from_userid))
            if rows > 0:
                updates[table] = rows
                logger.info(f"Updated {rows} rows in {table}")

        # Update WEBREPORTS creator and editor
        query = self._get_update_query("WEBREPORTS", col_names["creator"])
        rows = self.execute_update(query, (to_userid, from_userid))
        if rows > 0:
            updates["WEBREPORTS.CREATOR"] = rows
            logger.info(f"Updated {rows} rows in WEBREPORTS.CREATOR")

        query = self._get_update_query("WEBREPORTS", col_names["lasteditedby"])
        rows = self.execute_update(query, (to_userid, from_userid))
        if rows > 0:
            updates["WEBREPORTS.LASTEDITEDBY"] = rows
            logger.info(f"Updated {rows} rows in WEBREPORTS.LASTEDITEDBY")

        # Update SAVED_FILTERS creator
        query = self._get_update_query("SAVED_FILTERS", col_names["creatorid"])
        rows = self.execute_update(query, (to_userid, from_userid))
        if rows > 0:
            updates["SAVED_FILTERS.CREATORID"] = rows
            logger.info(f"Updated {rows} rows in SAVED_FILTERS.CREATORID")

        # Update SAVED_COLUMN_HEADINGS_FILTERS username (uses LOGINNAME not USERID!)
        query = self._get_update_query(
            "SAVED_COLUMN_HEADINGS_FILTERS", col_names["username"]
        )
        rows = self.execute_update(query, (to_loginname, from_loginname))
        if rows > 0:
            updates["SAVED_COLUMN_HEADINGS_FILTERS.USERNAME"] = rows
            logger.info(
                f"Updated {rows} rows in SAVED_COLUMN_HEADINGS_FILTERS.USERNAME"
            )

        return updates

    @abstractmethod
    def _get_update_query(self, table: str, column: str) -> str:
        """Get the SQL UPDATE query for a specific table and column."""
        pass

    def delete_user(self, userid: int) -> Dict[str, int]:
        """
        Delete user from USERS and USER_NAMES tables.
        Returns a dict with table names and rows deleted.
        """
        deletions = {}

        # Delete from USERS table first (has FK to USER_NAMES)
        query = self._get_delete_query("USERS")
        rows = self.execute_update(query, (userid,))
        deletions["USERS"] = rows
        logger.info(f"Deleted {rows} rows from USERS")

        # Delete from USER_NAMES table
        query = self._get_delete_query("USER_NAMES")
        rows = self.execute_update(query, (userid,))
        deletions["USER_NAMES"] = rows
        logger.info(f"Deleted {rows} rows from USER_NAMES")

        return deletions

    @abstractmethod
    def _get_delete_query(self, table: str) -> str:
        """Get the SQL DELETE query for a specific table."""
        pass

    @abstractmethod
    def _get_column_names(self) -> Dict[str, str]:
        """Get database-specific column names mapping."""
        pass


class DB2Adapter(DatabaseAdapter):
    """IBM DB2 database adapter."""

    def __init__(self, connection_string: str):
        super().__init__(connection_string)
        self.schema = '"DBO     "'  # DB2 schema with trailing spaces

    def connect(self) -> None:
        """Establish DB2 connection."""
        try:
            import ibm_db
            import ibm_db_dbi

            logger.info("Connecting to DB2 database...")
            self.connection = ibm_db_dbi.connect(self.connection_string, "", "")
            self.cursor = self.connection.cursor()
            logger.info("Successfully connected to DB2")
        except ImportError:
            raise ImportError("ibm_db library not installed. Run: pip install ibm-db")
        except Exception as e:
            logger.error(f"Failed to connect to DB2: {e}")
            raise

    def disconnect(self) -> None:
        """Close DB2 connection."""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
            logger.info("Disconnected from DB2")

    def execute_query(
        self, query: str, params: Optional[tuple] = None
    ) -> List[Dict[str, Any]]:
        """Execute a SELECT query and return results."""
        try:
            if params:
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)

            columns = [desc[0] for desc in self.cursor.description]
            results = []
            for row in self.cursor.fetchall():
                results.append(dict(zip(columns, row)))
            return results
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            logger.error(f"Query: {query}")
            logger.error(f"Params: {params}")
            raise

    def execute_update(self, query: str, params: Optional[tuple] = None) -> int:
        """Execute an INSERT/UPDATE/DELETE query and return rows affected."""
        try:
            if params:
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)
            return self.cursor.rowcount
        except Exception as e:
            logger.error(f"Update execution failed: {e}")
            logger.error(f"Query: {query}")
            logger.error(f"Params: {params}")
            raise

    def begin_transaction(self) -> None:
        """Begin a transaction (DB2 auto-starts transactions)."""
        pass

    def commit(self) -> None:
        """Commit the current transaction."""
        self.connection.commit()
        logger.debug("Transaction committed")

    def rollback(self) -> None:
        """Rollback the current transaction."""
        self.connection.rollback()
        logger.warning("Transaction rolled back")

    def _get_user_query(self) -> str:
        """Get the SQL query for retrieving user by loginname."""
        cols = self._get_column_names()
        return f'SELECT {cols["userid"]}, {cols["loginname"]}, {cols["displayname"]}, {cols["isaduser"]} FROM {self.schema}.USER_NAMES WHERE {cols["loginname"]} = ?'

    def _get_all_users_query(self) -> str:
        """Get the SQL query for retrieving all users."""
        cols = self._get_column_names()
        return f'SELECT {cols["userid"]}, {cols["loginname"]}, {cols["displayname"]}, {cols["isaduser"]} FROM {self.schema}.USER_NAMES ORDER BY {cols["loginname"]}'

    def _get_update_query(self, table: str, column: str) -> str:
        """Get the SQL UPDATE query for a specific table and column."""
        return f"UPDATE {self.schema}.{table} SET {column} = ? WHERE {column} = ?"

    def _get_delete_query(self, table: str) -> str:
        """Get the SQL DELETE query for a specific table."""
        return f"DELETE FROM {self.schema}.{table} WHERE USERID = ?"

    def _get_column_names(self) -> Dict[str, str]:
        """Get database-specific column names mapping."""
        return {
            "userid": "USERID",
            "loginname": "LOGINNAME",
            "displayname": "DISPLAYNAME",
            "isaduser": "ISADUSER",
            "creator": "CREATOR",
            "lasteditedby": "LASTEDITEDBY",
            "creatorid": "CREATORID",
            "username": "USERNAME",
        }


class SQLServerAdapter(DatabaseAdapter):
    """Microsoft SQL Server database adapter."""

    def __init__(self, connection_string: str):
        super().__init__(connection_string)
        self.schema = "dbo"  # SQL Server schema

    def connect(self) -> None:
        """Establish SQL Server connection."""
        try:
            import pyodbc

            logger.info("Connecting to SQL Server database...")
            self.connection = pyodbc.connect(self.connection_string)
            self.cursor = self.connection.cursor()
            logger.info("Successfully connected to SQL Server")
        except ImportError:
            raise ImportError("pyodbc library not installed. Run: pip install pyodbc")
        except Exception as e:
            logger.error(f"Failed to connect to SQL Server: {e}")
            raise

    def disconnect(self) -> None:
        """Close SQL Server connection."""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
            logger.info("Disconnected from SQL Server")

    def execute_query(
        self, query: str, params: Optional[tuple] = None
    ) -> List[Dict[str, Any]]:
        """Execute a SELECT query and return results."""
        try:
            if params:
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)

            columns = [desc[0] for desc in self.cursor.description]
            results = []
            for row in self.cursor.fetchall():
                results.append(dict(zip(columns, row)))
            return results
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            logger.error(f"Query: {query}")
            logger.error(f"Params: {params}")
            raise

    def execute_update(self, query: str, params: Optional[tuple] = None) -> int:
        """Execute an INSERT/UPDATE/DELETE query and return rows affected."""
        try:
            if params:
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)
            return self.cursor.rowcount
        except Exception as e:
            logger.error(f"Update execution failed: {e}")
            logger.error(f"Query: {query}")
            logger.error(f"Params: {params}")
            raise

    def begin_transaction(self) -> None:
        """Begin a transaction (SQL Server auto-starts transactions)."""
        pass

    def commit(self) -> None:
        """Commit the current transaction."""
        self.connection.commit()
        logger.debug("Transaction committed")

    def rollback(self) -> None:
        """Rollback the current transaction."""
        self.connection.rollback()
        logger.warning("Transaction rolled back")

    def _get_user_query(self) -> str:
        """Get the SQL query for retrieving user by loginname."""
        cols = self._get_column_names()
        return f'SELECT {cols["userid"]}, {cols["loginname"]}, {cols["displayname"]}, {cols["isaduser"]} FROM {self.schema}.USER_NAMES WHERE {cols["loginname"]} = ?'

    def _get_all_users_query(self) -> str:
        """Get the SQL query for retrieving all users."""
        cols = self._get_column_names()
        return f'SELECT {cols["userid"]}, {cols["loginname"]}, {cols["displayname"]}, {cols["isaduser"]} FROM {self.schema}.USER_NAMES ORDER BY {cols["loginname"]}'

    def _get_update_query(self, table: str, column: str) -> str:
        """Get the SQL UPDATE query for a specific table and column."""
        return f"UPDATE {self.schema}.{table} SET {column} = ? WHERE {column} = ?"

    def _get_delete_query(self, table: str) -> str:
        """Get the SQL DELETE query for a specific table."""
        return f"DELETE FROM {self.schema}.{table} WHERE UserID = ?"

    def _get_column_names(self) -> Dict[str, str]:
        """Get database-specific column names mapping."""
        return {
            "userid": "UserID",
            "loginname": "LoginName",
            "displayname": "DisplayName",
            "isaduser": "IsADUser",
            "creator": "Creator",
            "lasteditedby": "LastEditedBy",
            "creatorid": "CreatorID",
            "username": "Username",
        }


def create_adapter(db_type: str, connection_string: str) -> DatabaseAdapter:
    """
    Factory function to create the appropriate database adapter.

    Args:
        db_type: Either 'db2' or 'mssql'
        connection_string: Database connection string

    Returns:
        DatabaseAdapter instance
    """
    db_type = db_type.lower()

    if db_type == "db2":
        return DB2Adapter(connection_string)
    elif db_type in ("mssql", "sqlserver"):
        return SQLServerAdapter(connection_string)
    else:
        raise ValueError(f"Unsupported database type: {db_type}. Use 'db2' or 'mssql'.")
