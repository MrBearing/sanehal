"""Work around ros2/rviz#463 for the Jazzy shader shipped in the Operator image."""
from hashlib import sha256
from pathlib import Path


def patch(path):
    source = path.read_bytes()
    # Do not rewrite a different upstream shader on an image upgrade.
    if sha256(source).hexdigest() != (
            '5530580da9d7c94fcd4b0524e95fc1b889c221f3f8bc01be2f042bdabfbccca8'):
        print('RViz shader changed, skipping palette workaround. Retest #53.')
        return
    # OGRE validates before applying the material's palette=1 uniform.
    # Give the sampler its correct unit at link time when supported.
    source = source.replace(
        b'#version 120',
        b'#version 120\n#extension GL_ARB_shading_language_420pack : enable')
    source = source.replace(
        b'uniform sampler1D palette;', b'layout(binding = 1) uniform sampler1D palette;')
    path.write_bytes(source)


if __name__ == '__main__':
    patch(Path('/opt/ros/jazzy/share/rviz_rendering/ogre_media/materials/'
               'glsl120/indexed_8bit_image.frag'))
