"""在 Blender 后台进程中创建并检查网格，不写入工程文件。"""
import bpy


def main():
    bpy.ops.mesh.primitive_cube_add(size=2, location=(1, 2, 3))
    cube = bpy.context.object
    cube.name = "CLI_Check_Cube"
    bpy.context.view_layer.update()
    obj = bpy.context.scene.objects[cube.name]
    dimensions = tuple(obj.dimensions)
    if dimensions != (2, 2, 2) or len(obj.data.vertices) != 8:
        raise RuntimeError("立方体尺寸或顶点数不符")
    print(f"PASS Blender {bpy.app.version_string} | {obj.name} | "
          f"dimensions={dimensions} | vertices={len(obj.data.vertices)}")


if __name__ == "__main__":
    main()
