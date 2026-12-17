// BlackBoard/ui/src/components/cortex/NodeDiamondProgram.ts
/**
 * @ai-rules
 * - import type for all graphology and sigma types
 * - no WebGL constants from WebGLRenderingContext at top level
 * - no enums or parameter properties
 */
import { NodeProgram, drawDiscNodeHover, drawDiscNodeLabel } from 'sigma/rendering';
import { floatColor } from 'sigma/utils';
import type { Attributes } from 'graphology-types';
import type { ProgramInfo } from 'sigma/rendering';
import type { NodeDisplayData, RenderParams } from 'sigma/types';

const GL_TRIANGLES = 4 as const;
const GL_FLOAT = 5126 as const;
const GL_UNSIGNED_BYTE = 5121 as const;

const UNIFORMS = ['u_sizeRatio', 'u_correctionRatio', 'u_cameraAngle', 'u_matrix'] as const;

export class NodeDiamondProgram<
  N extends Attributes = Attributes,
  E extends Attributes = Attributes,
  G extends Attributes = Attributes
> extends NodeProgram<(typeof UNIFORMS)[number], N, E, G> {
  getDefinition() {
    return {
      VERTICES: 6,
      VERTEX_SHADER_SOURCE: `
        attribute vec2 a_position;
        attribute float a_size;
        attribute vec4 a_color;
        attribute vec4 a_id;
        attribute float a_angle;
        uniform float u_sizeRatio;
        uniform float u_correctionRatio;
        uniform float u_cameraAngle;
        uniform mat3 u_matrix;
        varying vec4 v_color;
        const float bias = 255.0 / 254.0;
        const float sqrt_8 = sqrt(8.0);
        void main() {
          float size = a_size * u_correctionRatio / u_sizeRatio * sqrt_8;
          float angle = a_angle + u_cameraAngle;
          vec2 diffVector = size * vec2(cos(angle), sin(angle));
          vec2 position = a_position + diffVector;
          gl_Position = vec4((u_matrix * vec3(position, 1)).xy, 0, 1);
          #ifdef PICKING_MODE
          v_color = a_id;
          #else
          v_color = a_color;
          #endif
          v_color.a *= bias;
        }
      `,
      FRAGMENT_SHADER_SOURCE: `
        precision mediump float;
        varying vec4 v_color;
        void main(void) {
          gl_FragColor = v_color;
        }
      `,
      METHOD: GL_TRIANGLES,
      UNIFORMS,
      ATTRIBUTES: [
        { name: 'a_position', size: 2, type: GL_FLOAT },
        { name: 'a_size', size: 1, type: GL_FLOAT },
        { name: 'a_color', size: 4, type: GL_UNSIGNED_BYTE, normalized: true },
        { name: 'a_id', size: 4, type: GL_UNSIGNED_BYTE, normalized: true }
      ],
      CONSTANT_ATTRIBUTES: [
        { name: 'a_angle', size: 1, type: GL_FLOAT }
      ],
      CONSTANT_DATA: [[0], [Math.PI / 2], [-Math.PI / 2], [Math.PI / 2], [Math.PI], [-Math.PI / 2]]
    };
  }

  processVisibleItem(nodeIndex: number, startIndex: number, data: NodeDisplayData): void {
    const array = this.array;
    array[startIndex] = data.x;
    array[startIndex + 1] = data.y;
    array[startIndex + 2] = data.size;
    array[startIndex + 3] = floatColor(data.color);
    array[startIndex + 4] = nodeIndex;
  }

  setUniforms(params: RenderParams, { gl, uniformLocations }: ProgramInfo): void {
    const { u_sizeRatio, u_correctionRatio, u_cameraAngle, u_matrix } = uniformLocations;
    gl.uniform1f(u_sizeRatio, params.sizeRatio);
    gl.uniform1f(u_correctionRatio, params.correctionRatio);
    gl.uniform1f(u_cameraAngle, params.cameraAngle);
    gl.uniformMatrix3fv(u_matrix, false, params.matrix);
  }

  drawHover = drawDiscNodeHover;
  drawLabel = drawDiscNodeLabel;
}
