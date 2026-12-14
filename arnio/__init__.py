"""Arnio — Trust every DataFrame.

Validate, clean, and profile pandas DataFrames.

    import arnio as ar

    result = ar.validate(df, schema)
    report = ar.profile(df)
    cleaned = ar.clean(df, ["strip_whitespace", "drop_duplicates"])
"""

# -- Integrations (side-effect: registers pandas accessor) ------------------
import arnio.integrations  # noqa: F401
from arnio._contract import DataContract as DataContract
from arnio._contract import DriftConfig as DriftConfig
from arnio._contract import load_contract as load_contract
from arnio._diff import ColumnDelta as ColumnDelta
from arnio._diff import DatasetDiff as DatasetDiff
from arnio._diff import diff as diff
from arnio._doctor import DoctorReport as DoctorReport
from arnio._doctor import doctor as doctor
from arnio._guard import Collision as Collision
from arnio._guard import KeyConflict as KeyConflict
from arnio._guard import KeyPreview as KeyPreview
from arnio._guard import preview_keys as preview_keys
from arnio._guard_report import GuardFinding as GuardFinding
from arnio._guard_report import GuardReport as GuardReport
from arnio._inspect import Finding as Finding
from arnio._inspect import Inspection as Inspection
from arnio._inspect import inspect as inspect
from arnio._merge import MatchChange as MatchChange
from arnio._merge import MergePreview as MergePreview
from arnio._merge import MergeTotal as MergeTotal
from arnio._merge import preview_merge as preview_merge
from arnio._monitor import guard as guard
from arnio._monitor import learn as learn
from arnio._protection import Protection as Protection
from arnio._protection import ProtectionError as ProtectionError
from arnio._protection import Violation as Violation
from arnio._protection import max_row_loss as max_row_loss
from arnio._protection import no_new_nulls as no_new_nulls
from arnio._protection import preserve_sum as preserve_sum
from arnio._protection import preserve_unique as preserve_unique
from arnio._protection import protect as protect
from arnio._updates import UpdateInfo as UpdateInfo
from arnio._updates import check_for_updates as check_for_updates
from arnio._version import __version__ as __version__
from arnio.clean import Pipeline as Pipeline
from arnio.clean import clean as clean
from arnio.clean._preview import CleaningPreview as CleaningPreview
from arnio.clean._preview import StepPreview as StepPreview
from arnio.clean._preview import preview as preview
from arnio.clean._registry import list_steps as list_steps

# -- Cleaning step registration ---------------------------------------------
from arnio.clean._registry import register_step as register_step
from arnio.clean._registry import unregister_step as unregister_step
from arnio.exceptions import AdapterError as AdapterError

# -- Exceptions -------------------------------------------------------------
from arnio.exceptions import ArnioError as ArnioError
from arnio.exceptions import CleaningError as CleaningError
from arnio.exceptions import PipelineError as PipelineError
from arnio.exceptions import SchemaError as SchemaError
from arnio.exceptions import ValidationError as ValidationError
from arnio.gates import check as check
from arnio.profile import ColumnProfile as ColumnProfile
from arnio.profile import ProfileReport as ProfileReport
from arnio.profile import profile as profile
from arnio.profile import suggest as suggest
from arnio.schema import URL as URL
from arnio.schema import UUID as UUID
from arnio.schema import Bool as Bool
from arnio.schema import Date as Date
from arnio.schema import DateTime as DateTime
from arnio.schema import Email as Email

# -- Field types ------------------------------------------------------------
from arnio.schema import Field as Field
from arnio.schema import Float as Float
from arnio.schema import Int as Int
from arnio.schema import IPAddress as IPAddress
from arnio.schema import PhoneNumber as PhoneNumber
from arnio.schema import Regex as Regex

# -- Classes ----------------------------------------------------------------
from arnio.schema import Schema as Schema
from arnio.schema import String as String
from arnio.schema._diff import FieldDiff as FieldDiff

# -- Schema operations ------------------------------------------------------
from arnio.schema._diff import SchemaDiff as SchemaDiff
from arnio.schema._diff import diff_schemas as diff_schemas
from arnio.schema._inference import infer_schema as infer_schema
from arnio.schema._serde import schema_from_dict as schema_from_dict
from arnio.schema._serde import schema_from_json as schema_from_json
from arnio.schema._serde import schema_from_yaml as schema_from_yaml
from arnio.schema._serde import schema_to_dict as schema_to_dict
from arnio.schema._serde import schema_to_json as schema_to_json
from arnio.schema._serde import schema_to_yaml as schema_to_yaml
from arnio.validate import Issue as Issue
from arnio.validate import ValidationResult as ValidationResult

# -- Functions (primary API surface) ----------------------------------------
from arnio.validate import validate as validate

__all__ = [
    "URL",
    "UUID",
    "AdapterError",
    # Exceptions
    "ArnioError",
    "Bool",
    "CleaningError",
    "CleaningPreview",
    "Collision",
    "ColumnDelta",
    "ColumnProfile",
    "DataContract",
    "DatasetDiff",
    "Date",
    "DateTime",
    "DoctorReport",
    "DriftConfig",
    "Email",
    # Field types
    "Field",
    "FieldDiff",
    "Finding",
    "Float",
    "GuardFinding",
    "GuardReport",
    "IPAddress",
    "Inspection",
    "Int",
    "Issue",
    "KeyConflict",
    "KeyPreview",
    "MatchChange",
    "MergePreview",
    "MergeTotal",
    "PhoneNumber",
    "Pipeline",
    "PipelineError",
    "ProfileReport",
    "Protection",
    "ProtectionError",
    "Regex",
    # Classes
    "Schema",
    "SchemaDiff",
    "SchemaError",
    "StepPreview",
    "String",
    "UpdateInfo",
    "ValidationError",
    "ValidationResult",
    "Violation",
    # Version
    "__version__",
    "check",
    "check_for_updates",
    "clean",
    "diff",
    "diff_schemas",
    "doctor",
    "guard",
    "infer_schema",
    "inspect",
    "learn",
    "list_steps",
    "load_contract",
    "max_row_loss",
    "no_new_nulls",
    "preserve_sum",
    "preserve_unique",
    "preview",
    "preview_keys",
    "preview_merge",
    "profile",
    "protect",
    # Step registration
    "register_step",
    "schema_from_dict",
    "schema_from_json",
    "schema_from_yaml",
    # Schema operations
    "schema_to_dict",
    "schema_to_json",
    "schema_to_yaml",
    "suggest",
    "unregister_step",
    # Functions
    "validate",
]
