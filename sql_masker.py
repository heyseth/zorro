import argparse
import json
import sys
import os
import sqlglot
from sqlglot.expressions import Identifier

def load_mapping(map_file_path, reverse=False):
    """Loads the JSON mapping and optionally reverses it for unmasking."""
    with open(map_file_path, 'r') as f:
        mapping = json.load(f)
        
    # Ensure all keys are lowercase for case-insensitive matching
    if reverse:
        return {str(v).lower(): str(k) for k, v in mapping.items()}
    else:
        return {str(k).lower(): str(v) for k, v in mapping.items()}

def generate_blank_mapping(sql_content, dialect=None):
    """Scrapes the SQL AST for all unique identifiers to create a blank JSON template."""
    unique_identifiers = set()
    statements = sqlglot.parse(sql_content, read=dialect)
    for stmt in statements:
        if stmt:
            # Recursively find all Identifier nodes in the AST
            for node in stmt.find_all(Identifier):
                unique_identifiers.add(node.this.lower())
                
    # Create a dictionary with empty strings as values
    return {name: "" for name in sorted(unique_identifiers)}

def mask_sql(sql_content, active_map, dialect=None, pretty=False):
    """Parses SQL into an AST, transforms identifiers, and outputs the new SQL."""
    def transform_node(node):
        # We only care about Identifiers (tables, columns, aliases)
        if isinstance(node, Identifier):
            name_lower = node.this.lower()
            
            if name_lower in active_map and active_map[name_lower] != "":
                new_name = active_map[name_lower]
                # Return a new Identifier node, preserving quotes if they existed
                return Identifier(this=new_name, quoted=node.args.get("quoted"))
                
        return node

    statements = sqlglot.parse(sql_content, read=dialect)
    transformed_statements = []
    
    for stmt in statements:
        if stmt:
            transformed_stmt = stmt.transform(transform_node)
            transformed_statements.append(transformed_stmt.sql(dialect=dialect, pretty=pretty))
            
    return ";\n\n".join(transformed_statements) + ";"

import re

def simple_replace(text, active_map):
    """Performs simple string replacement using word boundaries for non-SQL text."""
    if not active_map:
        return text
    
    # Sort keys by length descending to prevent partial matches (e.g., 'id' before 'identity')
    # although \b should handle most of this, it's safer.
    sorted_keys = sorted(active_map.keys(), key=len, reverse=True)
    
    # Create a regex pattern that matches any of the keys with word boundaries
    # We use a lambda to look up the replacement in the active_map
    pattern = re.compile(r'\b(' + '|'.join(re.escape(k) for k in sorted_keys) + r')\b', re.IGNORECASE)
    
    def replace_func(match):
        key = match.group(0).lower()
        return active_map.get(key, match.group(0))

    return pattern.sub(replace_func, text)

def main():
    parser = argparse.ArgumentParser(description="2-Way SQL Obfuscator and Mapping Generator.")
    parser.add_argument("sql_file", help="Path to the SQL file to process.")
    # Made map_file optional (nargs='?') so it isn't required when generating a template
    parser.add_argument("map_file", nargs="?", help="Path to the JSON mapping dictionary (optional if generating template).")
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--mask", action="store_true", help="Forward pass: Proprietary -> Generic")
    group.add_argument("--unmask", action="store_true", help="Reverse pass: Generic -> Proprietary")
    group.add_argument("--map", action="store_true", help="Scrape SQL and generate a blank mapping.json")
    
    parser.add_argument("--dialect", default=None, help="Specify SQL dialect (e.g., postgres, snowflake, bigquery).")
    parser.add_argument("--output", default=None, help="Path to save output. Defaults vary based on the action.")
    
    args = parser.parse_args()

    # Read the SQL file
    try:
        with open(args.sql_file, 'r') as f:
            sql_content = f.read()
    except FileNotFoundError:
        print(f"Error: SQL file '{args.sql_file}' not found.", file=sys.stderr)
        sys.exit(1)

    # ACTION 1: Generate Blank Mapping
    if args.map:
        try:
            mapping_dict = generate_blank_mapping(sql_content, dialect=args.dialect)
            
            # Determine output filename for the JSON map
            output_file = args.output if args.output else (args.map_file if args.map_file else "blank_mapping.json")
            
            with open(output_file, 'w') as f:
                json.dump(mapping_dict, f, indent=4)
            print(f"Success: Blank mapping template with {len(mapping_dict)} identifiers saved to '{output_file}'")
            sys.exit(0)
        except sqlglot.errors.ParseError as e:
            print(f"SQL Parsing Error during scraping: {e}", file=sys.stderr)
            sys.exit(1)

    # ACTION 2 & 3: Masking or Unmasking
    if not args.map_file:
        parser.error("The map_file argument is required when using --mask or --unmask.")

    # Determine default output filename for SQL
    if not args.output:
        input_dir = os.path.dirname(args.sql_file)
        base_name = os.path.basename(args.sql_file)
        name, ext = os.path.splitext(base_name)
        
        prefix = "masked_" if args.mask else "unmasked_"
        new_filename = f"{prefix}{name}{ext}"
        args.output = os.path.join(input_dir, new_filename) if input_dir else new_filename

    try:
        active_map = load_mapping(args.map_file, reverse=args.unmask)
        processed_sql = mask_sql(sql_content, active_map, dialect=args.dialect)

        with open(args.output, 'w') as f:
            f.write(processed_sql)
        print(f"Success: Processed SQL saved to '{args.output}'")
    except FileNotFoundError:
        print(f"Error: Mapping file '{args.map_file}' not found.", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: '{args.map_file}' is not a valid JSON file.", file=sys.stderr)
        sys.exit(1)
    except sqlglot.errors.ParseError as e:
        print(f"SQL Parsing Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()