"""Material tools: add expressions, connect nodes, inspect material graphs."""

from _common import _exec, asset_exec, _safe

def register(mcp, send_fn):


    @mcp.tool()
    def add_material_expression(material_path: str, expression_type: str,
                                x: int = 0, y: int = 0) -> str:
        """Add a material expression node to a material. expression_type examples:
        'MaterialExpressionTextureSample', 'MaterialExpressionConstant3Vector',
        'MaterialExpressionFresnel', 'MaterialExpressionMultiply',
        'MaterialExpressionLerp', 'MaterialExpressionScalarParameter',
        'MaterialExpressionVectorParameter', 'MaterialExpressionTextureCoordinate'."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
expr_type_name = {_safe(expression_type)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
else:
    expr_class = getattr(unreal, expr_type_name, None)
    if expr_class is None:
        print("ERROR: Expression type '" + expr_type_name + "' not found")
    else:
        expr = unreal.MaterialEditingLibrary.create_material_expression(mat, expr_class, {x}, {y})
        if expr:
            print(f"Added {{expr.get_name()}} ({{expr.get_class().get_name()}}) at ({x}, {y})")
        else:
            print("ERROR: Failed to create expression")
""")

    @mcp.tool()
    def connect_material_to_property(material_path: str, expression_name: str,
                                     output_name: str, property_name: str) -> str:
        """Connect a material expression output to a material property input.
        property_name examples: 'MP_BaseColor', 'MP_Metallic', 'MP_Roughness',
        'MP_Normal', 'MP_EmissiveColor', 'MP_Opacity', 'MP_OpacityMask'.
        output_name is usually '' (empty string) for the default output."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
expr_name = {_safe(expression_name)}
out_name = {_safe(output_name)}
prop_name = {_safe(property_name)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
else:
    # Find the expression by name. Material.Expressions is protected on UE 5.1+;
    # use the BobBotLib reflection-backed getter instead.
    all_exprs = unreal.BobBotLib.get_material_expressions(mat)
    target_expr = None
    for expr in all_exprs:
        if expr.get_name() == expr_name:
            target_expr = expr
            break
    if target_expr is None:
        print("ERROR: Expression '" + expr_name + "' not found in material")
        print("Available expressions:")
        for expr in all_exprs:
            print(f"  {{expr.get_name()}} ({{expr.get_class().get_name()}})")
    else:
        prop = getattr(unreal.MaterialProperty, prop_name, None)
        if prop is None:
            print("ERROR: Property '" + prop_name + "' not recognized")
        else:
            result = unreal.MaterialEditingLibrary.connect_material_property(target_expr, out_name, prop)
            if result:
                print(f"Connected {{target_expr.get_name()}} -> " + prop_name)
            else:
                print("ERROR: Failed to connect")
""")

    @mcp.tool()
    def connect_material_expressions(material_path: str, from_expression_name: str,
                                     from_output_name: str, to_expression_name: str,
                                     to_input_name: str) -> str:
        """Wire one material expression's output to another expression's input.
        from_output_name is usually '' for the default output. to_input_name is the
        named input pin on the target expression, e.g. 'A' or 'B' on a Multiply.
        Call get_material_graph first to read expression names and input pin names.
        Sits beside connect_material_to_property, which wires an expression to a
        root material property instead of to another expression."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
from_name = {_safe(from_expression_name)}
from_out = {_safe(from_output_name)}
to_name = {_safe(to_expression_name)}
to_in = {_safe(to_input_name)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
else:
    # Material.Expressions is protected on UE 5.1+; the reflection-backed getter
    # is the same one connect_material_to_property uses to resolve names.
    all_exprs = unreal.BobBotLib.get_material_expressions(mat)
    from_expr = None
    to_expr = None
    for expr in all_exprs:
        if expr.get_name() == from_name:
            from_expr = expr
        if expr.get_name() == to_name:
            to_expr = expr
    if from_expr is None or to_expr is None:
        print("ERROR: Expression not found. from='" + from_name + "' found=" + str(from_expr is not None) +
              ", to='" + to_name + "' found=" + str(to_expr is not None))
        print("Available expressions:")
        for expr in all_exprs:
            print(f"  {{expr.get_name()}} ({{expr.get_class().get_name()}})")
    else:
        result = unreal.MaterialEditingLibrary.connect_material_expressions(from_expr, from_out, to_expr, to_in)
        if result:
            unreal.MaterialEditingLibrary.recompile_material(mat)
            print(f"Connected {{from_expr.get_name()}} -> {{to_expr.get_name()}}." + (to_in or "(default input)"))
        else:
            print("ERROR: Failed to connect (check the output and input pin names with get_material_graph)")
""")

    @mcp.tool()
    def create_material_function(name: str, path: str = "/Game") -> str:
        """Create an empty Material Function asset. Build its graph afterwards with
        add_material_expression and connect_material_expressions, then wire the
        result to the function's output. path is a content folder, e.g.
        '/Game/Materials'. Save the asset once its graph is complete."""
        return _exec(f"""
import unreal
fn_name = {_safe(name)}
dest = {_safe(path)}
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
factory = unreal.MaterialFunctionFactoryNew()
fn = asset_tools.create_asset(fn_name, dest, unreal.MaterialFunction, factory)
if fn is None:
    print("ERROR: Failed to create material function '" + fn_name + "' at " + dest)
else:
    unreal.EditorAssetLibrary.save_loaded_asset(fn)
    print(f"Created {{fn.get_class().get_name()}} at {{fn.get_path_name()}}")
""")

    @mcp.tool()
    def create_material_parameter_collection(name: str, path: str = "/Game",
                                             scalar_parameters: str = "",
                                             vector_parameters: str = "") -> str:
        """Create a Material Parameter Collection asset. Materials read its values
        globally through a CollectionParameter expression, and game code writes them
        per world through GetParameterCollectionInstance. scalar_parameters and
        vector_parameters are optional comma-separated names to seed; scalars default
        to 0.0 and vectors to (0,0,0,0). path is a content folder."""
        return _exec(f"""
import unreal
coll_name = {_safe(name)}
dest = {_safe(path)}
scalar_names = [s.strip() for s in {_safe(scalar_parameters)}.split(",") if s.strip()]
vector_names = [s.strip() for s in {_safe(vector_parameters)}.split(",") if s.strip()]
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
factory = unreal.MaterialParameterCollectionFactoryNew()
coll = asset_tools.create_asset(coll_name, dest, unreal.MaterialParameterCollection, factory)
if coll is None:
    print("ERROR: Failed to create parameter collection '" + coll_name + "' at " + dest)
else:
    if scalar_names:
        scalars = []
        for pn in scalar_names:
            p = unreal.CollectionScalarParameter()
            p.set_editor_property("parameter_name", pn)
            p.set_editor_property("default_value", 0.0)
            scalars.append(p)
        coll.set_editor_property("scalar_parameters", scalars)
    if vector_names:
        vectors = []
        for pn in vector_names:
            p = unreal.CollectionVectorParameter()
            p.set_editor_property("parameter_name", pn)
            p.set_editor_property("default_value", unreal.LinearColor(0, 0, 0, 0))
            vectors.append(p)
        coll.set_editor_property("vector_parameters", vectors)
    unreal.EditorAssetLibrary.save_loaded_asset(coll)
    got_scalars = [str(n) for n in coll.get_scalar_parameter_names()]
    got_vectors = [str(n) for n in coll.get_vector_parameter_names()]
    print(f"Created {{coll.get_class().get_name()}} at {{coll.get_path_name()}}")
    print(f"  scalars: {{got_scalars}}")
    print(f"  vectors: {{got_vectors}}")
""")

    @mcp.tool()
    def get_material_expressions(material_path: str) -> str:
        """List all expression nodes in a material with their types.

        UE 5.1+ moved the Material.Expressions array off the public reflection
        surface, so this walks the connected subgraph from each root material
        property using MaterialEditingLibrary instead of reading the array
        directly. Disconnected expressions are not visible to this walk."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
elif not isinstance(mat, unreal.Material):
    print("ERROR: '" + mat_path + "' is not a Material (" + mat.get_class().get_name() + ")")
else:
    mel = unreal.MaterialEditingLibrary
    # All possible material property roots. Some won't have a corresponding
    # enum value on every UE version — getattr-with-default keeps us robust.
    _PROP_NAMES = (
        "MP_BASE_COLOR", "MP_METALLIC", "MP_SPECULAR", "MP_ROUGHNESS",
        "MP_ANISOTROPY", "MP_EMISSIVE_COLOR", "MP_OPACITY", "MP_OPACITY_MASK",
        "MP_NORMAL", "MP_TANGENT", "MP_WORLD_POSITION_OFFSET",
        "MP_SUBSURFACE_COLOR", "MP_AMBIENT_OCCLUSION", "MP_REFRACTION",
    )
    discovered = {{}}
    queue = []
    for prop_name in _PROP_NAMES:
        prop = getattr(unreal.MaterialProperty, prop_name, None)
        if prop is None:
            continue
        root = mel.get_material_property_input_node(mat, prop)
        if root and root.get_name() not in discovered:
            discovered[root.get_name()] = root
            queue.append(root)
    while queue:
        expr = queue.pop()
        try:
            inputs = mel.get_inputs_for_material_expression(mat, expr)
        except Exception:
            inputs = []
        for inp in (inputs or []):
            if inp and inp.get_name() not in discovered:
                discovered[inp.get_name()] = inp
                queue.append(inp)

    print("Material: " + mat_path)
    print(f"Expressions ({{len(discovered)}}):")
    if not discovered:
        print("  (none — material has no expressions wired to root properties)")
    else:
        for expr in discovered.values():
            print(f"  {{expr.get_name()}} ({{expr.get_class().get_name()}})")
""")


    @mcp.tool()
    def get_material_graph(material_path: str) -> str:
        """Inspect a material's full expression graph: every node with class,
        editor position, parameter name and default value (for Scalar/Vector/Texture
        parameters), input connections, and which expressions feed which root
        material properties (BaseColor, Metallic, Roughness, Normal, EmissiveColor,
        Opacity, OpacityMask, AmbientOcclusion, Specular).

        Walks via MaterialEditingLibrary BFS from each root property — the
        Material.Expressions array is protected on UE 5.1+ and cannot be read
        directly. Orphan/disconnected expressions will not appear.

        Use this before modifying a material to understand existing wiring."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
elif not isinstance(mat, unreal.Material):
    print("ERROR: '" + mat_path + "' is not a Material (" + mat.get_class().get_name() + ")")
else:
    mel = unreal.MaterialEditingLibrary

    # All material property roots. Some entries may not exist on older UE
    # versions; getattr-with-default skips them silently.
    _ROOTS = (
        ("BaseColor", "MP_BASE_COLOR"),
        ("Metallic", "MP_METALLIC"),
        ("Specular", "MP_SPECULAR"),
        ("Roughness", "MP_ROUGHNESS"),
        ("Anisotropy", "MP_ANISOTROPY"),
        ("EmissiveColor", "MP_EMISSIVE_COLOR"),
        ("Opacity", "MP_OPACITY"),
        ("OpacityMask", "MP_OPACITY_MASK"),
        ("Normal", "MP_NORMAL"),
        ("Tangent", "MP_TANGENT"),
        ("WorldPositionOffset", "MP_WORLD_POSITION_OFFSET"),
        ("SubsurfaceColor", "MP_SUBSURFACE_COLOR"),
        ("AmbientOcclusion", "MP_AMBIENT_OCCLUSION"),
        ("Refraction", "MP_REFRACTION"),
    )

    # Step 1: BFS from every root property to discover the connected subgraph.
    discovered = {{}}      # name -> expression
    root_wiring = []      # list[(label, expression, output_name)]
    queue = []
    for label, prop_name in _ROOTS:
        prop = getattr(unreal.MaterialProperty, prop_name, None)
        if prop is None:
            continue
        try:
            root_expr = mel.get_material_property_input_node(mat, prop)
        except Exception:
            root_expr = None
        if root_expr:
            try:
                out_name = mel.get_material_property_input_node_output_name(mat, prop)
            except Exception:
                out_name = ""
            root_wiring.append((label, root_expr, out_name))
            if root_expr.get_name() not in discovered:
                discovered[root_expr.get_name()] = root_expr
                queue.append(root_expr)
    while queue:
        expr = queue.pop()
        try:
            inputs = mel.get_inputs_for_material_expression(mat, expr) or []
        except Exception:
            inputs = []
        for inp in inputs:
            if inp and inp.get_name() not in discovered:
                discovered[inp.get_name()] = inp
                queue.append(inp)

    # Step 2: build a reverse map: target_name -> [(source_name, source_to_input_name), ...]
    # so when listing inputs we can show which source expression feeds them.
    inbound = {{}}  # target_expr_name -> list[source_expr_name]
    for src_expr in discovered.values():
        try:
            src_inputs = mel.get_inputs_for_material_expression(mat, src_expr) or []
        except Exception:
            src_inputs = []
        for src_input in src_inputs:
            if src_input:
                inbound.setdefault(src_input.get_name(), []).append(src_expr.get_name())

    print("Material: " + mat_path)
    print(f"Expressions ({{len(discovered)}}):")
    if not discovered:
        print("  (none — material has no expressions wired to root properties)")

    def _safe_pos(expr):
        try:
            x, y = mel.get_material_expression_node_position(expr)
            return (int(x or 0), int(y or 0))
        except Exception:
            return (0, 0)

    def _safe_input_names(expr):
        try:
            names = mel.get_material_expression_input_names(expr) or []
            return list(names)
        except Exception:
            return []

    for expr in discovered.values():
        cls = expr.get_class().get_name()
        x, y = _safe_pos(expr)
        line = f"  {{expr.get_name()}} | {{cls}} | ({{x}},{{y}})"

        # Parameter expressions: print parameter name + value via the
        # MaterialEditingLibrary lookups (which work even when reading
        # the underlying property struct doesn't).
        try:
            if isinstance(expr, unreal.MaterialExpressionScalarParameter):
                pname = expr.get_editor_property("parameter_name")
                pval = mel.get_material_default_scalar_parameter_value(mat, pname)
                line += f" | param '{{pname}}' = {{pval}}"
            elif isinstance(expr, unreal.MaterialExpressionVectorParameter):
                pname = expr.get_editor_property("parameter_name")
                v = mel.get_material_default_vector_parameter_value(mat, pname)
                line += f" | param '{{pname}}' = ({{v.r}},{{v.g}},{{v.b}},{{v.a}})"
            elif isinstance(expr, unreal.MaterialExpressionTextureSampleParameter2D):
                pname = expr.get_editor_property("parameter_name")
                tex = mel.get_material_default_texture_parameter_value(mat, pname)
                tex_name = tex.get_path_name() if tex else "(none)"
                line += f" | param '{{pname}}' = {{tex_name}}"
        except Exception:
            pass

        print(line)

        # Input pin names
        in_names = _safe_input_names(expr)
        if in_names:
            print(f"    inputs: {{', '.join(in_names)}}")

        # Connections feeding INTO this expression (computed from the
        # inbound map populated above).
        sources = inbound.get(expr.get_name(), [])
        if sources:
            print(f"    fed by: {{', '.join(sources)}}")

    # Root property connections
    print("Root properties:")
    if not root_wiring:
        print("  (no root properties wired)")
    else:
        for label, root_expr, out_name in root_wiring:
            suffix = f".{{out_name}}" if out_name else ""
            print(f"  {{label}} <- {{root_expr.get_name()}}{{suffix}}")
""")

    @mcp.tool()
    def set_material_blend_mode(material_path: str, blend_mode: str) -> str:
        """Set the blend mode of a material. blend_mode: 'opaque', 'masked', 'translucent', 'additive', 'modulate', 'alpha_composite', 'alpha_holdout'."""
        safe_mode = blend_mode.strip().lower().replace(" ", "_")
        return asset_exec(material_path, f"""
_mode_str = {_safe(safe_mode)}
if not isinstance(asset, unreal.Material) and not isinstance(asset, unreal.MaterialInstance):
    print(f"ERROR: '{{asset.get_class().get_name()}}' is not a Material")
else:
    mode_map = {{
        "opaque": unreal.BlendMode.BLEND_OPAQUE,
        "masked": unreal.BlendMode.BLEND_MASKED,
        "translucent": unreal.BlendMode.BLEND_TRANSLUCENT,
        "additive": unreal.BlendMode.BLEND_ADDITIVE,
        "modulate": unreal.BlendMode.BLEND_MODULATE,
        "alpha_composite": unreal.BlendMode.BLEND_ALPHA_COMPOSITE,
        "alpha_holdout": unreal.BlendMode.BLEND_ALPHA_HOLDOUT,
    }}
    ue_mode = mode_map.get(_mode_str)
    if ue_mode is None:
        print(f"ERROR: Unknown blend mode '{{_mode_str}}'. Valid modes: {{', '.join(mode_map.keys())}}")
    else:
        asset.set_editor_property("BlendMode", ue_mode)
        # Recompile if it's a Material (not an instance)
        if isinstance(asset, unreal.Material):
            try:
                unreal.MaterialEditingLibrary.recompile_material(asset)
            except Exception as e:
                unreal.log_warning(f"Recompile warning: {{e}}")
        unreal.EditorAssetLibrary.save_loaded_asset(asset)
        print(f"Set blend mode to '{{_mode_str}}' on {{asset.get_path_name()}}")
""")

    @mcp.tool()
    def get_material_complexity(material_path: str) -> str:
        """Compact perf summary for a material. Reports total expression count and
        flags overcomplicated materials. Counts include disconnected expressions
        (impossible via the BFS-based get_material_expressions tool).
        Thresholds: COMPLEX >50 expressions, OVERCOMPLEX >150."""
        return _exec(f"""
import unreal
mat_path = {_safe(material_path)}
mat = unreal.EditorAssetLibrary.load_asset(mat_path)
if mat is None:
    print("ERROR: Material '" + mat_path + "' not found")
elif not isinstance(mat, unreal.Material):
    print("ERROR: '" + mat_path + "' is not a Material (" + mat.get_class().get_name() + ")")
else:
    exprs = unreal.BobBotLib.get_material_expressions(mat)
    total = len(exprs)
    by_type = {{}}
    for e in exprs:
        cls = e.get_class().get_name()
        by_type[cls] = by_type.get(cls, 0) + 1
    flag = "OK"
    if total > 150:
        flag = "OVERCOMPLEX"
    elif total > 50:
        flag = "COMPLEX"
    print(f"{{mat_path}} | expressions={{total}} | {{flag}}")
    if by_type:
        top = sorted(by_type.items(), key=lambda kv: -kv[1])[:5]
        for cls, n in top:
            print(f"  {{cls}}: {{n}}")
""")

