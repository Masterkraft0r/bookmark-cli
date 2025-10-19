import dataclasses as d
import json
import os
import pathlib as p
import sys
import typing as t

import click

EntryType = t.Literal["file", "dir", "git"]


@d.dataclass
class DatabaseEntry:
    description: str
    groups: set[str]
    type: EntryType
    path: p.Path

    @t.override
    def __str__(self) -> str:
        return f"""Type:        {self.type}
Groups:      {", ".join(sorted(self.groups))}
Path:        {self.path}
Description: {self.description}
"""

    @t.override
    def __repr__(self) -> str:
        return str(self)


Database = dict[str, DatabaseEntry]


@d.dataclass
class Context:
    write_back: bool
    db: Database


def resolve_type(path: p.Path) -> EntryType:
    if path.is_symlink():
        return resolve_type(path.resolve())
    elif path.is_file():
        return "file"
    elif path.is_dir():
        if (path / ".git").is_dir():
            return "git"
        else:
            return "dir"
    else:
        raise click.ClickException("Type of path is not supported.")


def validate_type(path: p.Path, type: EntryType) -> None:
    match type:
        case "file" if not path.is_file():
            raise click.ClickException("Path is not a file.")

        case "dir" if not path.is_dir():
            raise click.ClickException("Path is not a directory.")

        case "git" if not path.is_dir() or not (path / ".git").is_dir():
            raise click.ClickException("Path is not a git repository.")

        case _:
            pass


name_argument = click.argument("name", metavar="NAME", help="The name of the bookmark.")


@click.group()
@click.pass_context
def bookmark_cli(ctx: click.Context):
    with open(f"{os.environ['HOME']}/.cache/bookmark-cli/database.json") as f:
        ctx.obj = {"write_back": False, "db": t.cast(Database, json.load(f))}


@bookmark_cli.command()
@name_argument
@click.argument(
    "path",
    metavar="PATH",
    required=False,
    default=p.Path(),
    type=click.Path(
        exists=True,
        file_okay=True,
        dir_okay=True,
        writable=False,
        readable=False,
        executable=False,
        resolve_path=False,
        allow_dash=False,
        path_type=p.Path,
    ),
    help="The path of the bookmark.",
)
@click.option(
    "group",
    "g",
    "groups",
    metavar="GROUP",
    nargs="*",
    default=set(),
    type=set,
    help="The group or groups of the bookmark.",
)
@click.option("type", "t", metavar="TYPE", choice=t.get_args(EntryType), default=None, help="The type of the bookmark.")
@click.option("description", "d", metavar="DESCRIPTION", default="", help="The description of the bookmark")
@click.pass_context
def add(ctx: click.Context, name: str, path: p.Path, groups: set[str], type: EntryType | None, description: str):
    if type is None:
        type = resolve_type(path)
    else:
        validate_type(path, type)

    obj = t.cast(Context, ctx.obj)

    if name in obj.db:
        raise click.ClickException(f"{name} already exists.")

    obj.db[name] = DatabaseEntry(description=description, groups=groups, path=path, type=type)
    obj.write_back = True

    ctx.obj = obj

    print(f"Added bookmark {name}.", file=sys.stderr)


@bookmark_cli.command()
@click.argument("name", metavar="NAME")
@click.option(
    "all",
    "a",
)
@click.pass_context
def remove(ctx: click.Context, name: str):
    obj = t.cast(Context, ctx.obj)

    if name not in obj.db:
        raise click.ClickException(f"{name} does not exists.")

    del obj.db[name]
    obj.write_back = True

    ctx.obj = obj

    print(f"Removed bookmark {name}.", file=sys.stderr)


@bookmark_cli.command()
@click.argument("name", metavar="NAME")
@click.option(
    "path",
    "p",
    metavar="PATH",
    default=None,
    type=click.Path(
        exists=True,
        file_okay=True,
        dir_okay=True,
        writable=False,
        readable=False,
        executable=False,
        resolve_path=False,
        allow_dash=False,
        path_type=p.Path,
    ),
)
@click.option("type", "t", metavar="TYPE", choice=t.get_args(EntryType), default=None)
@click.option("group_add", "g", metavar="GROUP", nargs="*", type=set, default=None)
@click.option("group_rm", "g", metavar="GROUP", nargs="*", type=set, default=None)
@click.option("description", "d", metavar="DESCRIPTION", default=None)
@click.pass_context
def edit(
    ctx: click.Context,
    name: str,
    path: p.Path | None,
    type: EntryType | None,
    group_add: set[str] | None,
    group_rm: set[str] | None,
    description: str | None,
):
    obj = t.cast(Context, ctx.obj)

    if name not in obj.db:
        raise click.ClickException(f"{name} does not exists.")

    entry = obj.db[name]

    if path:
        if not path.exists():
            raise click.ClickException("Path does not exist.")

        if entry.path != path:
            obj.write_back = True

        entry.path = path

    if type:
        validate_type(entry.path, type)

        if entry.type != type:
            obj.write_back = True

        entry.type = type
    elif not type and path:
        validate_type(entry.path, entry.type)

    if group_add:
        entry.groups |= group_add

    if group_rm:
        entry.groups -= group_rm

    if description:
        if entry.description != description:
            obj.write_back = True

        entry.description = description

    print(f"Edited bookmark {name}", file=sys.stderr)


@bookmark_cli.command()
@click.argument("name", metavar="NAME")
@click.option("show_all", "a", is_flag=True, default=False)
@click.pass_obj
def query(obj: Context, name: str, show_all: bool):
    if name not in obj.db:
        raise click.ClickException(f"{name} does not exists.")

    entry = obj.db[name]

    if show_all:
        print(entry)
    else:
        print(entry.path)


@bookmark_cli.command()
@click.option("show_all", "a", is_flag=True, default=False)
@click.pass_obj
def list(obj: Context, show_all: bool):
    for name in obj.db:
        print(name)
        if show_all:
            print(str(obj.db[name]).replace("\n", "\n    "))
