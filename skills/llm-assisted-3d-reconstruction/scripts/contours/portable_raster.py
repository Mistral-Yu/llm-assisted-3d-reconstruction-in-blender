"""NumPy triangle rasterizer using pixel centers at half-integers."""
import numpy as np


def rasterize(points, triangles, size, coverage_only=False):
    width, height = size
    if not np.isfinite(points).all():
        raise ValueError("Non-finite projected vertices")
    no_face = len(triangles)
    if coverage_only:
        result = np.zeros(width*height, dtype=bool)
    else:
        depth = np.zeros(width*height)
        result = np.full(width*height, no_face, dtype=np.int32)
    vertices = points[triangles]
    first, second, third = vertices.transpose(1, 0, 2)
    b = second-first
    c = third-first
    determinant = b[:, 0]*c[:, 1] - b[:, 1]*c[:, 0]
    lower = np.maximum(0, np.floor(vertices[:, :, :2].min(axis=1)))
    upper = np.minimum([width-1,height-1], np.ceil(vertices[:, :, :2].max(axis=1)))
    valid = (vertices[:, :, 2] > 0).all(axis=1) & (np.abs(determinant) >= 1e-12)
    valid &= (upper >= lower).all(axis=1)
    faces = np.flatnonzero(valid)
    lower, upper = lower[faces].astype(np.int64), upper[faces].astype(np.int64)
    span = upper-lower+1
    count = np.prod(span, axis=1)
    edge = np.r_[0, np.cumsum(count)]
    for offset in range(0, int(edge[-1]), 160_000):
        slots = np.arange(offset, min(offset+160_000, edge[-1]))
        local_id = np.searchsorted(edge[1:], slots, side="right")
        face = faces[local_id]
        index = slots-edge[local_id]
        x = lower[local_id, 0]+index % span[local_id, 0]
        y = lower[local_id, 1]+index // span[local_id, 0]
        dx, dy = x+.5-first[face, 0], y+.5-first[face, 1]
        u = (dx*c[face, 1]-dy*c[face, 0])/determinant[face]
        v = (b[face, 0]*dy-b[face, 1]*dx)/determinant[face]
        inside = (u>=0) & (v>=0) & (u+v<=1)
        pixel = (y*width+x)[inside]
        if coverage_only:
            result[pixel] = True
            continue
        face, u, v = face[inside], u[inside], v[inside]
        d = (1-u-v)*first[face, 2]+u*second[face, 2]+v*third[face, 2]
        # Preserve the first rendered face when depths tie, including across chunks.
        changed = np.unique(pixel[d > depth[pixel]])
        result[changed] = no_face
        np.maximum.at(depth, pixel, d)
        nearest = d == depth[pixel]
        np.minimum.at(result, pixel[nearest], face[nearest])
    if not coverage_only:
        result[result == no_face] = -1
    return result.reshape(height, width)


def _scanline_coverage(points, triangles, size):
    """Find the horizontal pixel interval covered by each triangle on each row."""
    width, height = size
    verts = points[triangles]
    a,b,c = verts.transpose(1,0,2)
    b,c = b-a,c-a
    det = b[:,0]*c[:,1] - b[:,1]*c[:,0]
    bottom = np.maximum(0, np.ceil(verts[:,:,1].min(axis=1)-.5-1e-9))
    top = np.minimum(height-1, np.floor(verts[:,:,1].max(axis=1)-.5+1e-9))
    valid = (top >= bottom) & (np.abs(det) >= 1e-12) & (verts[:,:,2]>0).all(axis=1)
    faces = np.flatnonzero(valid)
    h = (top[faces]-bottom[faces]+1).astype(np.int64)
    if h.sum() > 160_000:
        # Keep intermediates bounded for unusually dense or large projections.
        return None
    starts = np.cumsum(h)-h
    offset = np.arange(int(h.sum()))-np.repeat(starts,h)
    ids = np.repeat(faces,h)
    ys = bottom[ids].astype(np.int64)+offset
    ax = a[ids,0]
    dy = ys+.5-a[ids,1]
    du = c[ids,1]/det[ids]
    dv = -b[ids,1]/det[ids]
    u0 = -dy*c[ids,0]/det[ids]
    v0 = b[ids,0]*dy/det[ids]
    left = np.full(len(ids), -np.inf)
    right = np.full(len(ids), np.inf)
    useful = np.ones(len(ids),bool)
    for slope,bias in ((du,u0),(dv,v0),(-du-dv,1-u0-v0)):
        positive,negative = slope>0,slope<0
        zero = ~(positive|negative)
        # Float rounding at an exact row boundary can differ from per-pixel
        # evaluation. Fall back to that evaluation for this projection.
        if np.any(zero & (np.abs(bias) < 1e-9)):
            return None
        useful &= ~(zero & (bias < 0))
        crossing = np.divide(-bias,slope,where=~zero,out=np.zeros_like(bias))
        np.maximum(left,crossing,out=left,where=positive)
        np.minimum(right,crossing,out=right,where=negative)
    left, right = left+ax-.5, right+ax-.5
    tolerance = 1e-9
    useful &= (left <= right+tolerance) & (right >= -tolerance) & (left <= width-1+tolerance)
    left, right, ys = left[useful], right[useful], ys[useful]
    # Only geometric bounds can be ambiguous. Plain image clipping is exact.
    for bound in (left, right):
        visible = bound[(bound >= -tolerance) & (bound <= width-1+tolerance)]
        if np.any(np.abs(visible-np.rint(visible)) < tolerance):
            return None
    x0 = np.ceil(np.maximum(0, left)).astype(np.int64)
    x1 = np.floor(np.minimum(width-1, right)).astype(np.int64)
    valid=x0<=x1
    base=ys[valid]*(width+1)
    count=width*height+height
    delta=np.bincount(base+x0[valid],minlength=count)-np.bincount(base+x1[valid]+1,minlength=count)
    return np.cumsum(delta.reshape(height,width+1)[:,:-1],axis=1)>0



def raster_coverage(points, triangles, size):
    """Return silhouette coverage, retaining per-pixel evaluation for edge ties."""
    if not np.isfinite(points).all():
        raise ValueError("Non-finite projected vertices")
    mask = _scanline_coverage(points, triangles, size)
    if mask is not None:
        return mask
    return rasterize(points, triangles, size, coverage_only=True)
