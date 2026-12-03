"""Lightweight in-memory mock of Houdini's `hou` module for offline unit/integration tests."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Any


class Error(Exception):
    pass


class Vector2:
    def __init__(self, x: float = 0.0, y: float = 0.0) -> None:
        self._x = float(x)
        self._y = float(y)

    def __getitem__(self, idx: int) -> float:
        return (self._x, self._y)[idx]

    def __iter__(self):
        return iter((self._x, self._y))


class Color:
    def __init__(self, rgb: Any = 0.0, g: float | None = None, b: float | None = None) -> None:
        if g is not None and b is not None:
            self._rgb = (float(rgb), float(g), float(b))
        elif isinstance(rgb, (tuple, list)):
            self._rgb = (float(rgb[0]), float(rgb[1]), float(rgb[2]))
        else:
            self._rgb = (float(rgb), float(rgb), float(rgb))

    def rgb(self) -> tuple[float, float, float]:
        return self._rgb


class _EnumItem:
    def __init__(self, name: str) -> None:
        self._name = name

    def __str__(self) -> str:
        return self._name


class exprLanguage:
    Hscript = _EnumItem("exprLanguage.Hscript")
    Python = _EnumItem("exprLanguage.Python")


class rampBasis:
    Constant = _EnumItem("rampBasis.Constant")
    Linear = _EnumItem("rampBasis.Linear")
    CatmullRom = _EnumItem("rampBasis.CatmullRom")
    MonotoneCubic = _EnumItem("rampBasis.MonotoneCubic")
    Bezier = _EnumItem("rampBasis.Bezier")
    BSpline = _EnumItem("rampBasis.BSpline")
    Hermite = _EnumItem("rampBasis.Hermite")


class rampParmType:
    Float = _EnumItem("rampParmType.Float")
    Color = _EnumItem("rampParmType.Color")


class nodeFlag:
    DisplayComment = _EnumItem("nodeFlag.DisplayComment")


class attribData:
    Float = _EnumItem("attribData.Float")
    Int = _EnumItem("attribData.Int")
    String = _EnumItem("attribData.String")


class primType:
    Polygon = _EnumItem("primType.Polygon")
    VDB = _EnumItem("primType.VDB")


class Ramp:
    def __init__(self, basis: Any, keys: Any, values: Any) -> None:
        self._basis = list(basis)
        self._keys = list(keys)
        self._values = list(values)

    def basis(self) -> list[Any]:
        return list(self._basis)

    def keys(self) -> list[float]:
        return list(self._keys)

    def values(self) -> list[Any]:
        return list(self._values)

    def isColor(self) -> bool:
        return bool(self._values and isinstance(self._values[0], (tuple, list)))


class Keyframe:
    def __init__(self) -> None:
        self._frame = 1.0
        self._value = 0.0
        self._expr: str | None = None

    def setFrame(self, f: float) -> None:
        self._frame = float(f)

    def frame(self) -> float:
        return self._frame

    def setValue(self, v: float) -> None:
        self._value = float(v)

    def value(self) -> float:
        return self._value

    def setExpression(self, expr: str) -> None:
        self._expr = expr

    def expression(self) -> str | None:
        return self._expr


class MockParmTemplate:
    def __init__(
        self,
        name: str,
        label: str,
        ptype: str = "Float",
        default: Any = 0.0,
        num_components: int = 1,
        min_v: float = 0.0,
        max_v: float = 10.0,
        menu_items: tuple[str, ...] = (),
        menu_labels: tuple[str, ...] = (),
    ) -> None:
        self._name = name
        self._label = label
        self._type = _EnumItem(f"parmTemplateType.{ptype}")
        self._default = default
        self._num_components = num_components
        self._min = min_v
        self._max = max_v
        self._menu_items = menu_items
        self._menu_labels = menu_labels
        self._tags: dict[str, str] = {}
        self._callback = ""

    def name(self) -> str:
        return self._name

    def label(self) -> str:
        return self._label

    def type(self) -> Any:
        return self._type

    def numComponents(self) -> int:
        return self._num_components

    def minValue(self) -> float:
        return self._min

    def maxValue(self) -> float:
        return self._max

    def defaultValue(self) -> Any:
        return self._default

    def menuItems(self) -> tuple[str, ...]:
        return self._menu_items

    def menuLabels(self) -> tuple[str, ...]:
        return self._menu_labels

    def tags(self) -> dict[str, str]:
        return self._tags

    def setScriptCallback(self, cb: str) -> None:
        self._callback = cb


class FloatParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, num_components: int, default_value=(0.0,), min=0.0, max=10.0):
        super().__init__(name, label, "Float", default_value, num_components, min, max)


class IntParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, num_components: int, default_value=(0,), min=0, max=10):
        super().__init__(name, label, "Int", default_value, num_components, min, max)


class StringParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, num_components: int, default_value=("",)):
        super().__init__(name, label, "String", default_value, num_components)


class ToggleParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, default_value=False):
        super().__init__(name, label, "Toggle", default_value, 1)


class MenuParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, menu_items, menu_labels=()):
        super().__init__(name, label, "Menu", 0, 1, menu_items=tuple(menu_items), menu_labels=tuple(menu_labels))


class RampParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, ramp_type=None):
        super().__init__(name, label, "Ramp", None, 1)


class ButtonParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str, script_callback: str = ""):
        super().__init__(name, label, "Button", None, 1)
        self._callback = script_callback


class SeparatorParmTemplate(MockParmTemplate):
    def __init__(self, name: str):
        super().__init__(name, "", "Separator", None, 0)


class FolderParmTemplate(MockParmTemplate):
    def __init__(self, name: str, label: str):
        super().__init__(name, label, "Folder", None, 0)
        self._children: list[MockParmTemplate] = []

    def parmTemplates(self) -> list[MockParmTemplate]:
        return list(self._children)


class ParmTemplateGroup:
    def __init__(self, entries: list[MockParmTemplate] | None = None) -> None:
        self._entries: list[MockParmTemplate] = list(entries or [])

    def entries(self) -> list[MockParmTemplate]:
        return list(self._entries)

    def find(self, name: str) -> MockParmTemplate | None:
        for e in self._entries:
            if e.name() == name:
                return e
            if isinstance(e, FolderParmTemplate):
                for c in e._children:
                    if c.name() == name:
                        return c
        return None

    def append(self, tmpl: MockParmTemplate) -> None:
        self._entries.append(tmpl)

    def appendToFolder(self, folder: FolderParmTemplate, tmpl: MockParmTemplate) -> None:
        folder._children.append(tmpl)

    def remove(self, tmpl: MockParmTemplate) -> None:
        if tmpl in self._entries:
            self._entries.remove(tmpl)


class MockParm:
    def __init__(self, name: str, value: Any = 0.0, default: Any = 0.0) -> None:
        self._name = name
        self._value = value
        self._default = default
        self._expr = ""
        self._expr_lang = exprLanguage.Hscript
        self._keyframes: list[Keyframe] = []
        self._pressed = 0
        self._multiparm_instances: list[int] = []

    def name(self) -> str:
        return self._name

    def set(self, val: Any) -> None:
        self._value = val

    def eval(self) -> Any:
        return self._value

    def rawValue(self) -> Any:
        return self._value

    def evalAtFrame(self, _frame: float) -> Any:
        return self._value

    def evalAsRamp(self) -> Ramp:
        if isinstance(self._value, Ramp):
            return self._value
        return Ramp([rampBasis.Linear, rampBasis.Linear], [0.0, 1.0], [0.0, 1.0])

    def setExpression(self, expr: str, language: Any = None) -> None:
        self._expr = expr
        if language is not None:
            self._expr_lang = language

    def expression(self) -> str:
        return self._expr

    def expressionLanguage(self) -> Any:
        return self._expr_lang

    def isAtDefault(self) -> bool:
        return self._value == self._default and not self._expr

    def revertToDefaults(self) -> None:
        self._value = self._default
        self._expr = ""

    def pressButton(self) -> None:
        self._pressed += 1

    def setKeyframe(self, kf: Keyframe) -> None:
        self._keyframes = [k for k in self._keyframes if k.frame() != kf.frame()]
        self._keyframes.append(kf)

    def deleteKeyframeAtFrame(self, frame: float) -> None:
        self._keyframes = [k for k in self._keyframes if k.frame() != frame]

    def deleteAllKeyframes(self) -> None:
        self._keyframes.clear()

    def keyframes(self) -> list[Keyframe]:
        return sorted(self._keyframes, key=lambda k: k.frame())

    def insertMultiParmInstance(self, idx: int) -> None:
        cur = int(self._value)
        self._value = cur + 1

    def removeMultiParmInstance(self, idx: int) -> None:
        cur = int(self._value)
        self._value = max(0, cur - 1)


class MockParmTuple:
    def __init__(self, name: str, values: tuple[Any, ...]) -> None:
        self._name = name
        self._values = tuple(values)

    def name(self) -> str:
        return self._name

    def set(self, val: Any) -> None:
        self._values = tuple(val)

    def eval(self) -> tuple[Any, ...]:
        return self._values


class MockAttrib:
    def __init__(self, name: str, dtype: Any, size: int) -> None:
        self._name = name
        self._dtype = dtype
        self._size = size

    def name(self) -> str:
        return self._name

    def dataType(self) -> Any:
        return self._dtype

    def size(self) -> int:
        return self._size


class MockGeoElement:
    def __init__(self, number: int, attrs: dict[str, Any]) -> None:
        self._num = number
        self._attrs = attrs

    def number(self) -> int:
        return self._num

    def attribValue(self, name: str) -> Any:
        return self._attrs.get(name)

    def type(self) -> Any:
        return primType.Polygon


class MockBBox:
    def minvec(self) -> tuple[float, float, float]:
        return (-1.0, -1.0, -1.0)

    def maxvec(self) -> tuple[float, float, float]:
        return (1.0, 1.0, 1.0)


class MockGeometry:
    def __init__(self) -> None:
        self._points = [
            MockGeoElement(0, {"P": (0.0, 0.0, 0.0)}),
            MockGeoElement(1, {"P": (1.0, 0.0, 0.0)}),
            MockGeoElement(2, {"P": (1.0, 1.0, 0.0)}),
        ]
        self._prims = [MockGeoElement(0, {"Cd": (1.0, 0.5, 0.0)})]
        self.saved_paths: list[str] = []

    def boundingBox(self) -> MockBBox:
        return MockBBox()

    def points(self) -> list[MockGeoElement]:
        return self._points

    def prims(self) -> list[MockGeoElement]:
        return self._prims

    def pointAttribs(self) -> list[MockAttrib]:
        return [MockAttrib("P", attribData.Float, 3)]

    def primAttribs(self) -> list[MockAttrib]:
        return [MockAttrib("Cd", attribData.Float, 3)]

    def vertexAttribs(self) -> list[MockAttrib]:
        return []

    def globalAttribs(self) -> list[MockAttrib]:
        return [MockAttrib("varmap", attribData.String, 1)]

    def attribValue(self, name: str) -> Any:
        return "mock_detail"

    def pointGroups(self) -> list[Any]:
        return []

    def primGroups(self) -> list[Any]:
        return []

    def saveToFile(self, path: str) -> None:
        self.saved_paths.append(path)


class MockUsdAttr:
    def __init__(self, name: str, tname: str, val: Any) -> None:
        self._name = name
        self._tname = tname
        self._val = val

    def GetName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        return self._tname

    def Get(self) -> Any:
        return self._val


class MockUsdPrim:
    def __init__(self, path: str, ptype: str = "Xform", children: list[MockUsdPrim] | None = None) -> None:
        self._path = path
        self._ptype = ptype
        self._children = children or []

    def IsValid(self) -> bool:
        return True

    def IsActive(self) -> bool:
        return True

    def GetPath(self):
        class _P:
            def __init__(self, s: str) -> None:
                self.pathString = s
        return _P(self._path)

    def GetName(self) -> str:
        return self._path.rsplit("/", 1)[-1] or "/"

    def GetTypeName(self) -> str:
        return self._ptype

    def GetMetadata(self, _k: str) -> str:
        return "component"

    def GetChildren(self) -> list[MockUsdPrim]:
        return self._children

    def GetAttributes(self) -> list[MockUsdAttr]:
        return [MockUsdAttr("xformOp:translate", "double3", (0.0, 1.0, 0.0))]

    def GetRelationships(self) -> list[Any]:
        return []


class MockUsdStage:
    def __init__(self) -> None:
        self._prims: dict[str, MockUsdPrim] = {}
        hero = MockUsdPrim("/world/hero", "Mesh")
        world = MockUsdPrim("/world", "Xform", [hero])
        root = MockUsdPrim("/", "", [world])
        for p in (root, world, hero):
            self._prims[p._path] = p

    def GetPrimAtPath(self, path: str) -> MockUsdPrim | None:
        return self._prims.get(path)

    def GetRootLayer(self) -> Any:
        class _Layer:
            identifier = "anon:root.usda"
            subLayerPaths = ["shots/base.usda"]

        return _Layer()

    def GetSessionLayer(self) -> Any:
        class _Layer:
            identifier = "anon:session.usda"

        return _Layer()

    def GetMutedLayers(self) -> list[str]:
        return []

    def GetUsedLayers(self) -> list[Any]:
        return [self.GetRootLayer(), self.GetSessionLayer()]


class MockCategory:
    def __init__(self, name: str, types: list[str]) -> None:
        self._name = name
        self._types = {t: MockNodeType(t, self) for t in types}

    def name(self) -> str:
        return self._name

    def nodeTypes(self) -> dict[str, MockNodeType]:
        return self._types


class MockNodeType:
    def __init__(self, name: str, category: MockCategory, defn: Any = None) -> None:
        self._name = name
        self._category = category
        self._defn = defn

    def name(self) -> str:
        return self._name

    def description(self) -> str:
        return f"{self._name} node"

    def category(self) -> MockCategory:
        return self._category

    def definition(self) -> Any:
        return self._defn

    def helpUrl(self) -> str:
        return f"operator:{self._category.name()}/{self._name}"

    def parmTemplateGroup(self) -> ParmTemplateGroup:
        return ParmTemplateGroup([FloatParmTemplate("tx", "Translate X", 1, (0.0,))])


class MockHdaSection:
    def __init__(self, contents: str = "") -> None:
        self._contents = contents

    def contents(self) -> str:
        return self._contents

    def setContents(self, c: str) -> None:
        self._contents = c


class MockHdaDef:
    def __init__(self, lib_file: str, desc: str) -> None:
        self._lib_file = lib_file
        self._desc = desc
        self._sections = {"PythonModule": MockHdaSection("def hello(): return 1\n")}

    def description(self) -> str:
        return self._desc

    def libraryFilePath(self) -> str:
        return self._lib_file

    def version(self) -> str:
        return "1.0"

    def minNumInputs(self) -> int:
        return 0

    def maxNumInputs(self) -> int:
        return 1

    def sections(self) -> dict[str, MockHdaSection]:
        return self._sections

    def addSection(self, name: str, contents: str) -> None:
        self._sections[name] = MockHdaSection(contents)

    def updateFromNode(self, _node: Any) -> None:
        pass

    def save(self, _path: str, template_node: Any = None) -> None:
        pass


class MockNetworkBox:
    def __init__(self, name: str) -> None:
        self._name = name
        self._comment = ""
        self._items: list[Any] = []

    def name(self) -> str:
        return self._name

    def setComment(self, c: str) -> None:
        self._comment = c

    def comment(self) -> str:
        return self._comment

    def addItem(self, n: Any) -> None:
        self._items.append(n)

    def fitAroundContents(self) -> None:
        pass

    def setColor(self, _c: Any) -> None:
        pass

    def setPosition(self, _p: Any) -> None:
        pass

    def setSize(self, _s: Any) -> None:
        pass


class MockStickyNote:
    def __init__(self, name: str) -> None:
        self._name = name
        self._text = ""

    def name(self) -> str:
        return self._name

    def setText(self, t: str) -> None:
        self._text = t

    def text(self) -> str:
        return self._text

    def setPosition(self, _p: Any) -> None:
        pass

    def setSize(self, _s: Any) -> None:
        pass

    def setColor(self, _c: Any) -> None:
        pass


_DEFAULT_PARMS_BY_TYPE: dict[str, dict[str, Any]] = {
    "geo": {"shop_materialpath": ""},
    "skeleton": {"numjoints": 3},
    "box": {"size": (1.0, 1.0, 1.0), "sizex": 1.0, "tx": 0.0},
    "xform": {"tx": 0.0, "ty": 0.0, "tz": 0.0, "scale": 1.0},
    "attribwrangle": {"class": 2, "snippet": ""},
    "null": {},
    "filecache::2.0": {"file": "$HIP/geo/cache.$F4.bgeo.sc", "trange": 0, "f": (1, 240, 1), "execute": 0},
    "domelight::2.0": {"primpath": "/lights/dome", "intensity": 1.0, "exposure": 0.0, "color": (1.0, 1.0, 1.0)},
    "light::2.0": {"lighttype": "distant", "primpath": "/lights/key", "intensity": 1.0, "exposure": 0.0, "color": (1.0, 1.0, 1.0)},
    "materiallibrary": {},
    "mtlxstandard_surface": {"base_color": (0.8, 0.8, 0.8), "specular_roughness": 0.35, "metalness": 0.0},
    "assignmaterial": {"primpattern1": "", "matspecpath1": ""},
    "karmarendersettings": {"engine": "xpu", "pathtracedsamples": 64, "camera": "/cameras/cam1", "resolution": (1920, 1080), "picture": ""},
    "usdrender_rop": {"renderer": "BRAY_HdKarmaXPU", "outputimage": ""},
    "setvariant": {"primpattern1": "", "variantset1": "", "variantname1": ""},
    "lightlinker": {"lightprimpattern1": "", "primpattern1": "", "rule1": 0},
    "dopnet": {"substep": 1, "timescale": 1.0, "startframe": 1.0, "resetsim": 0},
    "noise": {"amp": 1.0},
    "rop_image": {"copoutput": ""},
}


class MockNode:
    def __init__(
        self,
        name: str,
        node_type: MockNodeType,
        parent: MockNode | None = None,
    ) -> None:
        self._name = name
        self._type = node_type
        self._parent = parent
        self._children: list[MockNode] = []
        self._pos = Vector2(0.0, 0.0)
        self._color = Color(0.8, 0.8, 0.8)
        self._inputs: dict[int, MockNode | None] = {}
        self._outputs: list[MockNode] = []
        self._flags = {"display": False, "render": False, "bypass": False, "template": False, "selectable": True}
        self._comment = ""
        self._user_data: dict[str, str] = {}
        self._parms: dict[str, MockParm] = {}
        self._parm_tuples: dict[str, MockParmTuple] = {}
        self._ptg = ParmTemplateGroup([FloatParmTemplate("tx", "Translate X", 1, (0.0,))])
        self._geo = MockGeometry()
        self._stage = MockUsdStage()
        self._errors: list[str] = []
        self._warnings: list[str] = []
        self._editable = True

        defaults = _DEFAULT_PARMS_BY_TYPE.get(node_type.name(), {})
        for k, v in defaults.items():
            if isinstance(v, tuple):
                self._parm_tuples[k] = MockParmTuple(k, v)
            else:
                self._parms[k] = MockParm(k, v, v)
        if "tx" not in self._parms:
            self._parms["tx"] = MockParm("tx", 0.0, 0.0)
        if "ramp" not in self._parms:
            self._parms["ramp"] = MockParm("ramp", Ramp([rampBasis.Linear, rampBasis.Linear], [0.0, 1.0], [0.0, 1.0]))
        if "items" not in self._parms:
            self._parms["items"] = MockParm("items", 1, 1)

    def path(self) -> str:
        if self._parent is None:
            return "/"
        p = self._parent.path()
        return f"/{self._name}" if p == "/" else f"{p}/{self._name}"

    def name(self) -> str:
        return self._name

    def setName(self, new_name: str, unique_name: bool = True) -> None:
        self._name = new_name

    def type(self) -> MockNodeType:
        return self._type

    def parent(self) -> MockNode | None:
        return self._parent

    def children(self) -> list[MockNode]:
        return list(self._children)

    def position(self) -> Vector2:
        return self._pos

    def setPosition(self, pos: Vector2) -> None:
        self._pos = pos

    def setColor(self, c: Color) -> None:
        self._color = c

    def setComment(self, c: str) -> None:
        self._comment = c

    def comment(self) -> str:
        return self._comment

    def setUserData(self, k: str, v: str) -> None:
        self._user_data[k] = v

    def setGenericFlag(self, _flag: Any, _val: bool) -> None:
        pass

    def errors(self) -> list[str]:
        return list(self._errors)

    def warnings(self) -> list[str]:
        return list(self._warnings)

    def isDisplayFlagSet(self) -> bool:
        return self._flags["display"]

    def setDisplayFlag(self, v: bool) -> None:
        self._flags["display"] = v

    def isRenderFlagSet(self) -> bool:
        return self._flags["render"]

    def setRenderFlag(self, v: bool) -> None:
        self._flags["render"] = v

    def isBypassed(self) -> bool:
        return self._flags["bypass"]

    def bypass(self, v: bool) -> None:
        self._flags["bypass"] = v

    def isTemplateFlagSet(self) -> bool:
        return self._flags["template"]

    def setTemplateFlag(self, v: bool) -> None:
        self._flags["template"] = v

    def setSelectableFlag(self, v: bool) -> None:
        self._flags["selectable"] = v

    def inputs(self) -> tuple[MockNode | None, ...]:
        if not self._inputs:
            return ()
        mx = max(self._inputs.keys())
        return tuple(self._inputs.get(i) for i in range(mx + 1))

    def outputs(self) -> tuple[MockNode, ...]:
        return tuple(self._outputs)

    def setInput(self, idx: int, src: MockNode | None, _out_idx: int = 0) -> None:
        self._inputs[idx] = src
        if src is not None and self not in src._outputs:
            src._outputs.append(self)

    def inputIndex(self, name: str) -> int:
        return 0 if name in ("diffuse", "basecolor", "input1") else -1

    def outputIndex(self, name: str) -> int:
        return 0 if name in ("clr", "output", "out") else -1

    def createNode(
        self,
        node_type: str,
        node_name: str | None = None,
        run_init_scripts: bool = True,
        exact_type_name: bool = False,
    ) -> MockNode:
        base = node_name or f"{node_type.split(':')[0]}1"
        existing = {c.name() for c in self._children}
        final_name = base
        counter = 1
        while final_name in existing:
            counter += 1
            final_name = f"{base}_{counter}"
        cat = self._type.category()
        nt = MockNodeType(node_type, cat)
        child = MockNode(final_name, nt, parent=self)
        self._children.append(child)
        return child

    def destroy(self) -> None:
        if self._parent is not None and self in self._parent._children:
            self._parent._children.remove(self)

    def parm(self, name: str) -> MockParm | None:
        return self._parms.get(name)

    def parmTuple(self, name: str) -> MockParmTuple | None:
        return self._parm_tuples.get(name)

    def parms(self) -> list[MockParm]:
        return list(self._parms.values())

    def parmTemplateGroup(self) -> ParmTemplateGroup:
        return self._ptg

    def setParmTemplateGroup(self, ptg: ParmTemplateGroup) -> None:
        self._ptg = ptg
        for e in ptg.entries():
            if e.name() not in self._parms and not isinstance(e, (FolderParmTemplate, SeparatorParmTemplate)):
                self._parms[e.name()] = MockParm(e.name(), e.defaultValue())

    def relativePathTo(self, other: MockNode) -> str:
        return f"../{other.name()}"

    def layoutChildren(self, items=(), horizontal_spacing=-1.0, vertical_spacing=-1.0) -> None:
        targets = items if items else self._children
        for i, c in enumerate(targets):
            c.setPosition(Vector2(0.0, -i * 1.5))

    def createNetworkBox(self, name: str | None = None) -> MockNetworkBox:
        return MockNetworkBox(name or "netbox1")

    def createStickyNote(self, name: str | None = None) -> MockStickyNote:
        return MockStickyNote(name or "stickynote1")

    def createDigitalAsset(self, name: str, hda_file_name: str, description: str = "", min_num_inputs: int = 0, max_num_inputs: int = 1) -> MockNode:
        defn = MockHdaDef(hda_file_name, description)
        self._type = MockNodeType(name, self._type.category(), defn=defn)
        return self

    def isEditable(self) -> bool:
        return self._editable

    def matchCurrentDefinition(self) -> None:
        self._editable = False

    def geometry(self) -> MockGeometry:
        return self._geo

    def stage(self) -> MockUsdStage:
        return self._stage

    def cook(self, force: bool = False) -> None:
        pass

    def render(self) -> None:
        pass

    def simulation(self) -> Any:
        class _SimObj:
            def name(self) -> str:
                return "smoke"

            def objid(self) -> int:
                return 0

            def subData(self) -> dict[str, Any]:
                return {"density": True, "vel": True}

        class _Sim:
            def time(self) -> float:
                return 0.5

            def memoryUsage(self) -> int:
                return 1024

            def objects(self) -> list[Any]:
                return [_SimObj()]

        return _Sim()

    def getPDGNode(self) -> Any:
        class _WI:
            state = _EnumItem("workItemState.CookedSuccess")

        class _PDG:
            workItems = [_WI(), _WI()]

        return _PDG()

    def cookWorkItems(self, block: bool = True) -> None:
        pass

    def dirtyAllTasks(self, _x: bool = False) -> None:
        pass


class MockHou:
    Error = Error
    Vector2 = Vector2
    Color = Color
    exprLanguage = exprLanguage
    rampBasis = rampBasis
    rampParmType = rampParmType
    nodeFlag = nodeFlag
    Ramp = Ramp
    Keyframe = Keyframe
    FloatParmTemplate = FloatParmTemplate
    IntParmTemplate = IntParmTemplate
    StringParmTemplate = StringParmTemplate
    ToggleParmTemplate = ToggleParmTemplate
    MenuParmTemplate = MenuParmTemplate
    RampParmTemplate = RampParmTemplate
    ButtonParmTemplate = ButtonParmTemplate
    SeparatorParmTemplate = SeparatorParmTemplate
    FolderParmTemplate = FolderParmTemplate

    def __init__(self) -> None:
        self.undo_groups: list[str] = []
        self._frame = 1.0
        self._fps = 24.0
        self._env: dict[str, str] = {"HIP": "/projects"}
        self._prefs: dict[str, str] = {"ui.scale": "1.0"}
        self._cats = {
            "Object": MockCategory("Object", ["geo", "cam", "subnet"]),
            "Sop": MockCategory("Sop", ["box", "xform", "attribwrangle", "null", "merge", "skeleton", "rigpose", "filecache::2.0", "axiom_solver"]),
            "Dop": MockCategory("Dop", ["dopnet", "pyrosolver"]),
            "Lop": MockCategory("Lop", ["domelight::2.0", "light::2.0", "materiallibrary", "assignmaterial", "karmarendersettings", "usdrender_rop", "setvariant", "lightlinker"]),
            "Cop": MockCategory("Cop", ["noise", "rop_image"]),
            "Top": MockCategory("Top", ["pythonscript"]),
            "Vop": MockCategory("Vop", ["principledshader::2.0", "const", "add"]),
            "Driver": MockCategory("Driver", ["ifd"]),
            "Apex": MockCategory("Apex", ["TransformObject", "rig::IKTwoBone"]),
        }
        self._root = MockNode("/", MockNodeType("root", self._cats["Object"]))
        for net_name, cat_name in (
            ("obj", "Object"),
            ("stage", "Lop"),
            ("img", "Cop"),
            ("tasks", "Top"),
            ("mat", "Vop"),
            ("out", "Driver"),
        ):
            n = MockNode(net_name, MockNodeType(net_name, self._cats[cat_name]), parent=self._root)
            self._root._children.append(n)

        hou_ref = self

        class _Undos:
            @contextlib.contextmanager
            def group(self_u, label: str):
                hou_ref.undo_groups.append(label)
                yield

        class _HipFile:
            def __init__(self) -> None:
                self._path = "/projects/untitled.hip"

            def path(self) -> str:
                return self._path

            def basename(self) -> str:
                return self._path.rsplit("/", 1)[-1]

            def hasUnsavedChanges(self) -> bool:
                return False

            def clear(self, suppress_save_prompt: bool = True) -> None:
                self._path = "untitled.hip"

            def save(self, file_name: str | None = None) -> None:
                if file_name:
                    self._path = file_name

            def load(self, file_name: str, suppress_save_prompt: bool = True) -> None:
                self._path = file_name

            def merge(self, file_name: str) -> None:
                pass

        class _Playbar:
            def __init__(self) -> None:
                self._fr = (1.0, 240.0)
                self._pr = (1.0, 240.0)
                self._playing = False

            def frameRange(self) -> tuple[float, float]:
                return self._fr

            def setFrameRange(self, s: float, e: float) -> None:
                self._fr = (s, e)

            def playbackRange(self) -> tuple[float, float]:
                return self._pr

            def setPlaybackRange(self, s: float, e: float) -> None:
                self._pr = (s, e)

            def isPlaying(self) -> bool:
                return self._playing

            def play(self) -> None:
                self._playing = True

            def reverse(self) -> None:
                self._playing = True

            def stop(self) -> None:
                self._playing = False

        class _Take:
            def __init__(self, name: str) -> None:
                self._name = name

            def name(self) -> str:
                return self._name

            def addChildTake(self, name: str) -> _Take:
                t = _Take(name)
                hou_ref._takes.append(t)
                return t

        self._takes = [_Take("Main")]
        self._cur_take = self._takes[0]
        self._selected: list[MockNode] = []

        class _Takes:
            def currentTake(self) -> _Take:
                return hou_ref._cur_take

            def setCurrentTake(self, t: _Take) -> None:
                hou_ref._cur_take = t

            def takes(self) -> list[_Take]:
                return list(hou_ref._takes)

            def findTake(self, name: str) -> _Take | None:
                for t in hou_ref._takes:
                    if t.name() == name:
                        return t
                return None

        self.undos = _Undos()
        self.hipFile = _HipFile()
        self.playbar = _Playbar()
        self.takes = _Takes()

    def isUIAvailable(self) -> bool:
        return False

    def selectedNodes(self) -> tuple[MockNode, ...]:
        return tuple(self._selected)

    def applicationVersionString(self) -> str:
        return "22.0.368"

    def licenseCategory(self) -> str:
        return "Commercial"

    def frame(self) -> float:
        return self._frame

    def setFrame(self, f: float) -> None:
        self._frame = float(f)

    def fps(self) -> float:
        return self._fps

    def setFps(self, f: float) -> None:
        self._fps = float(f)

    def getenv(self, k: str) -> str | None:
        return self._env.get(k)

    def putenv(self, k: str, v: str) -> None:
        self._env[k] = v

    def hscript(self, cmd: str) -> tuple[str, str]:
        return (f"executed:{cmd}", "")

    def getPreference(self, k: str) -> str | None:
        return self._prefs.get(k)

    def setPreference(self, k: str, v: str) -> None:
        self._prefs[k] = v

    def nodeTypeCategories(self) -> dict[str, MockCategory]:
        return self._cats

    def node(self, path: str) -> MockNode | None:
        if path == "/":
            return self._root
        parts = [p for p in path.split("/") if p]
        cur: MockNode = self._root
        for part in parts:
            nxt = next((c for c in cur._children if c.name() == part), None)
            if nxt is None:
                return None
            cur = nxt
        return cur

    def copyNodesTo(self, nodes: list[MockNode], dest: MockNode) -> list[MockNode]:
        out = []
        for n in nodes:
            out.append(dest.createNode(n.type().name(), node_name=f"{n.name()}_copy"))
        return out
