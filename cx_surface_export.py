"""Run with ChimeraX --script in an isolated, single-use BioDesk job folder."""
import os
from pathlib import Path
import sys


def local_only(event, args):
    # Unknown residue templates must not trigger a network lookup.
    if event in ('socket.getaddrinfo', 'socket.gethostbyname', 'socket.connect'):
        raise OSError('Local surface calculation only')


def export_surface(session):
    # macOS Launch Services can ignore the caller's cwd. The launcher copies
    # this script next to the two job inputs when starting an isolated GUI.
    folder = Path(__file__).resolve().parent
    if (folder / 'mode.txt').is_file():
        os.chdir(folder)
    stage = 'input'
    try:
        mode = Path('mode.txt').read_text(encoding='ascii').strip()
        if mode not in ('plain', 'esp') or not Path('input.cif').is_file():
            raise ValueError
        sys.addaudithook(local_only)
        import numpy as np
        from chimerax.atomic import AtomicStructure, MolecularSurface
        from chimerax.core.commands import run
        from chimerax.mmcif import get_cif_tables

        table, = get_cif_tables('input.cif', ['atom_site'])
        rows = np.asarray(table.fields(['id', 'Cartn_x', 'Cartn_y', 'Cartn_z']), dtype=np.float64)
        if not len(rows) or not np.isfinite(rows).all() or not np.array_equal(
                rows[:, 0], np.arange(1, len(rows) + 1)):
            raise ValueError
        run(session, 'open input.cif format mmcif inFileHistory false fetchEmdbMap false', log=False)
        model, = session.models.list(type=AtomicStructure)
        if model.id != (1,):
            raise ValueError

        stage = 'surface'
        run(session, 'surface #1', log=False)
        if mode == 'esp':
            stage = 'esp'
            run(session, 'coulombic #1 key false palette red-white-blue range -10,10', log=False)

        parts = []
        offset = 0
        for surface in session.models.list(type=MolecularSurface):
            if not surface.visible:
                continue
            stage = 'surface'
            transform = model.scene_position.inverse() * surface.scene_position
            vertices = np.asarray(transform.transform_points(surface.vertices), dtype=np.float32)
            normals = np.asarray(transform.transform_normals(surface.normals), dtype=np.float32)
            triangles = np.asarray(surface.masked_triangles, dtype=np.int32)
            n = len(vertices)
            if (not n or vertices.shape != (n, 3) or normals.shape != (n, 3)
                    or not np.isfinite(vertices).all() or not np.isfinite(normals).all()
                    or not len(triangles) or triangles.shape[1:] != (3,)
                    or triangles.min() < 0 or triangles.max() >= n):
                raise ValueError

            # The native map indexes one chain's surface atoms, not input rows.
            # The mmCIF reader may reorder atoms or collapse alternate sites.
            stage = 'atom_map'
            local = surface.vertex_to_atom_map()
            if local is None:
                local = surface.vertex_to_atom_map(surface.vertices)
            ids = surface.atoms.serial_numbers.astype(np.int32) - 1
            if (local.shape != (n,) or local.min() < 0 or local.max() >= len(ids)
                    or ids.min() < 0 or ids.max() >= len(rows) or len(np.unique(ids)) != len(ids)
                    or not np.allclose(surface.atoms.coords, rows[ids, 1:], rtol=0, atol=0.001)):
                raise ValueError

            if mode == 'esp':
                stage = 'esp'
                rgba = surface.vertex_colors
                if (rgba is None or rgba.shape != (n, 4) or rgba.dtype != np.uint8
                        or not np.isfinite([a.charge for a in surface.atoms]).all()):
                    raise ValueError
                rgb = rgba[:, :3]
                if not np.any(rgb[:, 0] != rgb[:, 2]):
                    raise ValueError
            else:
                rgb = np.full((n, 3), (0x86, 0xB8, 0xDD), dtype=np.uint8)
            parts.append((vertices, normals, triangles + offset, ids[local], rgb))
            offset += n

        stage = 'surface'
        if not parts:
            raise ValueError
        stage = 'output'
        arrays = dict(zip(('vertices', 'normals', 'triangles', 'atom_ids', 'colors'),
                          (np.concatenate(group) for group in zip(*parts))))
        with open('output.tmp', 'xb') as out:
            np.savez(out, **arrays)
        os.replace('output.tmp', 'output.npz')
    except Exception:
        Path('error.txt').write_text(stage, encoding='ascii')


if 'session' in globals():
    export_surface(session)
