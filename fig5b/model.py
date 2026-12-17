from slam import np, coo_matrix, spsolve
from sonar import RATE
class Motion:
    """First-order velocity response. All controllers see noisy navigation only."""
    def __init__(self, flow, seed):
        self.flow = flow
        self.pos = np.array([0., 0., -20.19])
        self.velocity = np.zeros(3)
        self.drift = np.zeros(2)
        self.estimate = np.zeros(2)
        self.noise = np.random.default_rng(seed).standard_normal((300000, 10))
        self.bias = .0006*self.noise[0, :2]
        self.k = 0

    def leg(self, target, lane, shift):
        actual, observations = [], []
        dt = 1/RATE
        a = np.exp(-dt/120)
        while True:
            noise = self.noise[self.k]
            self.bias = a*self.bias+.0006*np.sqrt(1-a*a)*noise[:2]
            self.drift += dt*self.bias+.005*np.sqrt(.01*dt)*noise[2:4]
            sensed = self.pos + [*self.drift, .015*noise[4]]
            angles = np.deg2rad(.03)*noise[5:8]
            actual.append([*self.pos, 0., 0., 0.])
            observations.append([self.k*dt+.01, *sensed, *angles, lane, 0])
            error = target-sensed
            error[:2] -= shift
            cmd = error.copy()
            cmd[:2] /= max(1.,np.linalg.norm(error[:2])/.72,abs(error[1])/.70)
            cmd[2]=np.clip(error[2],-.5,.5)
            x, y = (self.pos[:2]+350)/5
            i, j = int(x), int(y)
            row = self.flow[j:j+2, i]*(1-x+i)+self.flow[j:j+2, i+1]*(x-i)
            water = row[0]*(1-y+j)+row[1]*(y-j)
            if int(self.k*dt*2) != int((self.k-1)*dt*2) or self.k == 0:
                self.estimate += (water+.01*noise[8:]-self.estimate)*(1-np.exp(-.5/3))
            cmd[:2] += water-self.estimate
            self.velocity += (cmd-self.velocity)*(1-np.exp(-dt/.35))
            self.pos += dt*self.velocity
            self.k += 1
            if np.linalg.norm(error) < .12 and np.linalg.norm(self.velocity) < .18:
                return np.array(actual), np.array(observations)



def graph(xy,edges,return_sigma=True):
    # Eliminate intermediate odometry nodes. Brownian drift variance grows
    # with distance (0.3 m RMS over 400 m). Fix the first correction to zero.
    drift = .3**2 / 400
    distances = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    if not len(edges):
        result = xy.copy(), edges
        return (*result, np.sqrt(drift * distances.sum())) if return_sigma else result
    arc = np.r_[0., np.cumsum(np.maximum(.001, distances))]
    nodes, ends = np.unique(np.r_[0, edges[:, :2].astype(int).ravel()], return_inverse=True)
    n = len(nodes)-1
    pairs = np.vstack((np.column_stack((np.arange(n), np.arange(n)+1)), ends[1:].reshape(-1, 2)))
    graph = coo_matrix((np.tile([-1., 1.], len(pairs)),
                        (np.arange(len(pairs)).repeat(2), pairs.ravel())),
                       shape=(len(pairs), n+1)).tocsr()[:, 1:]
    target = np.vstack((np.zeros((n, 2)), edges[:, 2:4]))
    weights = np.r_[1 / (drift * np.diff(arc[nodes])), edges[:, 4]]
    for _ in range(4):
        lhs = graph.multiply(weights[:, None]).T
        information = (lhs @ graph).tocsc()
        correction = spsolve(information, lhs @ target)
        error = np.linalg.norm((graph @ correction-target)[n:], axis=1)
        weights[n:] = edges[:, 4] / np.maximum(1., error/.12)
    corrected = xy + np.column_stack([np.interp(arc, arc[nodes], np.r_[0., c])
                                 for c in correction.T])
    if return_sigma:
        last = np.zeros(n)
        last[-1] = 1.
        variance = spsolve(information, last)[-1] + drift * distances[nodes[-1]:].sum()
        return corrected, edges, np.sqrt(variance)
    return corrected, edges
