from __future__ import annotations
from pathlib import Path
import json
from queue import Queue
from typing import Any
import random
import copy

FPS = 60.0
default_fade_time = 1.0
default_transition_time = 1.0

#######################################################################################################################

# Class for motion segments.
# For type, 0 = linear, 1 = bezier, 2 = stepped, 3 = inverse stepped
# For each vertex, v[0] is time, v[1] is value
# v1 & v2 are only used for bezier type
class Segment:
    def __init__(self, type: int, 
                 v0: tuple[float, float], 
                 v3: tuple[float, float], 
                 v1: tuple[float, float] = (0.0, 0.0),
                 v2: tuple[float, float] = (0.0, 0.0)
                 ) -> None:
        self.type: int = type
        self.v0: tuple[float, float] = v0
        self.v1: tuple[float, float] = v1
        self.v2: tuple[float, float] = v2
        self.v3: tuple[float, float] = v3
        return

    def __str__(self) -> str:
        output: str = f'Type: {self.type}\n'
        output += f'Starting vertex: t={self.v0[0]}, val={self.v0[1]}\n'
        if self.type == 1:
            output += f'Bezier vertex 1: t={self.v1[0]}, val={self.v1[1]}\n'
            output += f'Bezier vertex 2: t={self.v2[0]}, val={self.v2[1]}\n'
        output += f'Stopping vertex: t={self.v3[0]}, val={self.v3[1]}\n'
        return output
    
    # Check if time is within bounds
    def contains(self, st: float) -> bool:
        return (self.v0[0] <= st < self.v3[0])

    # Convert time to parameter value
    def solve(self, st: float) -> float:
        # Raise exception if time is not within bounds
        if (st < self.v0[0]) or (self.v3[0] < st):
            raise ValueError(f'{st} is beyond segment bounds of ({self.v0[0]}, {self.v3[0]})')
        # Linear
        if self.type == 0:
            return self.linear(st, self.v0, self.v3)
        # Bezier
        elif self.type == 1:
            return self.bezier(st, self.v0, self.v1, self.v2, self.v3)
        # Stepped
        elif self.type == 2:
            return self.stepped(st, self.v0, self.v3)
        # Inverse stepped
        elif self.type == 3:
            return self.inv_stepped(st, self.v0, self.v3)
        # Exception
        else:
            raise ValueError(f'{self.type} is not a valid value for segment type.')
    
    # Read raw list and return instantiated segment objects in a list
    @staticmethod
    def load(input: list[float]) -> list[Segment]:
        segments: list[Segment] = list()
        ptr: int = 0
        while (ptr+2 < len(input)):
            # Uncast the type variable, very cursed
            type: int = int(input[ptr+2])
            v0: tuple[float, float] = (input[ptr], input[ptr+1])
            # Bezier type
            if type == 1:
                v1: tuple[float, float] = (input[ptr+3], input[ptr+4])
                v2: tuple[float, float] = (input[ptr+5], input[ptr+6])
                v3: tuple[float, float] = (input[ptr+7], input[ptr+8])
                segments.append(Segment(type, v0, v1=v1, v2=v2, v3=v3))
                ptr += 7
            # Linear or stepped type
            else:
                v3: tuple[float, float] = (input[ptr+3], input[ptr+4])
                segments.append(Segment(type, v0, v3))
                ptr += 3
        return segments
    
    # Solve for y given st (x) in a linear equation
    @staticmethod
    def linear(st: float, p0: tuple[float, float], p1: tuple[float, float]) -> float:
        # Normalise st to t
        t = (st-p0[0]) / (p1[0]-p0[0])
        y = t*(p1[1]-p0[1]) + p0[1]
        return y

    # Solve for y given st (x) in a cubic bezier
    @staticmethod
    def bezier(st: float, p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
        # Normalise st to t
        t = (st-p0[0]) / (p3[0]-p0[0])
        y = (1-t)**3 * p0[1] + 3*t*(1-t)**2 * p1[1] + 3*(1-t)*t**2 * p2[1] + t**3 * p3[1]
        return y

    # Solve for y given st (x) in a stepped function
    @staticmethod
    def stepped(st: float, p0: tuple[float, float], p1: tuple[float, float]) -> float:
        # Stepped always returns value at first vertex
        y = p0[1]
        return y

    # Solve for y given st (x) in a inverse stepped function
    @staticmethod
    def inv_stepped(st: float, p0: tuple[float, float], p1: tuple[float, float]) -> float:
        # Inverse stepped always returns value at second vertex
        y = p1[1]
        return y

# Class for motion curves.
class Curve:
    def __init__(self, target: str, id: str, segments: list[Segment]) -> None:
        self.target: str = target
        self.id: str = id
        self.segments: list[Segment] = segments
        return

    def __str__(self) -> str:
        output: str = f'\nTarget: {self.target}\nID: {self.id}\n'
        for segment in self.segments:
            output += segment.__str__()
        return output
    
    # Decentralised animation solver
    def solve(self, st: float) -> float:
        if st < 0:
            raise ValueError(f'Time of {st} cannot be smaller than 0')
        for segment in self.segments:
            if segment.contains(st):
                return segment.solve(st)
        # Pad remaining runtime with last valid value
        return self.segments[-1].v3[1]

    # Read raw list and return instantiated curve objects in a dict
    @staticmethod
    def load(input: list[dict]) -> dict[tuple[str, str], Curve]:
        curves: dict[tuple[str, str], Curve] = dict()
        for curve in input:
            target: str = str(curve['Target'])
            id: str = str(curve['Id'])
            segments: list[Segment] = Segment.load(curve['Segments'])
            curves[(target, id)] = Curve(target, id, segments)
        return curves

# Class for model motions
class Motion:
    def __init__(self, name: str, duration: float, curves: dict[tuple[str, str], Curve]) -> None:
        self.name: str = name
        self.duration: float = duration
        self.curves: dict[tuple[str, str], Curve] = curves
        return
    
    def __str__(self) -> str:
        output: str = f'\n\n\nMotion name: {self.name}\nDuration: {self.duration}\n'
        for curve in self.curves.values():
            output += curve.__str__()
        return output

    def param_ids(self) -> list[tuple[str, str]]:
        return list(self.curves.keys())

    def new_transition(self, start_val: dict[tuple[str, str], float], duration: float=default_fade_time, segment_type: int=1) -> Motion:
        curves: dict[tuple[str, str], Curve] = dict()
        for key, curve in self.curves.items():
            end_val = curve.solve(duration)
            v0: tuple[float, float] = (0.0, start_val[key])
            v1: tuple[float, float] = (duration/3.0, start_val[key])
            v2: tuple[float, float] = (duration*2.0/3.0, end_val)
            v3: tuple[float, float] = (duration, end_val)
            new_seg = Segment(segment_type, v0, v1=v1, v2=v2, v3=v3)
            new_curve = Curve(curve.target, curve.id, [new_seg])
            curves[(curve.target, curve.id)] = new_curve
        new_motion = Motion(self.name + '_transition', duration, curves)
        return new_motion

    # Decentralised animation solver
    def solve(self, st: float) -> dict[tuple[str, str], float]:
        if st < 0:
            raise ValueError(f'Time of {st} cannot be smaller than 0')
        if st > self.duration:
            raise ValueError(f'Time of {st} cannot be longer than motion duration')
        values: dict[tuple[str, str], float] = dict()
        for key, curve in self.curves.items():
            value: float = curve.solve(st)
            values[key] = value
        return values

    # Read from file and return instantiated motion object
    @staticmethod
    def load(file_path: Path) -> Motion:
        with open(file_path, 'r') as file:
            data = json.load(file, parse_int=float)
            curves = Curve.load(data['Curves'])
            motion = Motion(file_path.name.split('.')[0], data['Meta']['Duration'], curves)
        return motion

# Container class for queued motions
class QueuedMotion:
    def __init__(self, name: str, motion: Motion, wait: float=0.0, crop: float=0.0, loop: bool=False) -> None:
        self.name: str = name
        self.motion: Motion = motion
        self.wait: float = wait                                         # Doubles as transition duration for placeholder transitions
        self.crop: float = crop                                         # Doubles as segment type for placeholder transitions
        self.loop: bool = loop
        return

class Param:
    def __init__(self, id: str, value: float, blend: str='') -> None:
        self.id: str = id
        self.value: float = value
        self.blend: str = 'Add'
        return
    
    def __str__(self) -> str:
        output: str = f'ID: {self.id}\nValue: {self.value}\nBlend: {self.blend}\n'
        return output
    
    # Decentralised animation solver
    def solve(self) -> float:
        return self.value
    
    # Read raw list and return instantiated param objects in a dict
    @staticmethod
    def load(input: list[dict]) -> dict[str, Param]:
        params: dict[str, Param] = dict()
        for param in input:
            id: str = str(param['Id'])
            value: float = float(param['Value'])
            blend: str = str(param['Blend'])
            params[id] = Param(id, value, blend)
        return params

class Expression:
    def __init__(self, name: str, params: dict[str, Param]) -> None:
        self.name: str = name
        self.params: dict[str, Param] = params
        return
    
    def __str__(self) -> str:
        output: str = f'\n\n\nExpression name: {self.name}\n'
        for param in self.params.values():
            output += param.__str__()
        return output
    
    def param_ids(self) -> list[str]:
        return list(self.params.keys())
    
    def to_motion(self, start_val: dict[str, float], duration: float=default_fade_time, is_fade_out: bool=False) -> Motion:
        curves: dict[tuple[str, str], Curve] = dict()
        op: float = 1.0
        if is_fade_out:
            op = -1.0
        for id, param in self.params.items():
            end_val: float = start_val.get(id, 0) + (op * param.solve())
            v0: tuple[float, float] = (0.0, start_val.get(id, 0))
            v1: tuple[float, float] = (duration/3.0, start_val.get(id, 0))
            v2: tuple[float, float] = (duration*2.0/3.0, end_val)
            v3: tuple[float, float] = (duration, end_val)
            new_seg = Segment(1, v0, v1=v1, v2=v2, v3=v3)
            new_curve = Curve('Parameter', param.id, [new_seg])
            curves[('Parameter', param.id)] = new_curve
        new_motion = Motion(self.name + '_fade', duration, curves)
        return new_motion

    # Decentralised animation solver
    def solve(self) -> dict[tuple[str, str], float]:
        values: dict[tuple[str, str], float] = dict()
        for id, param in self.params.items():
            value: float = param.solve()
            values[('Parameter', id)] = value
        return values
    
    def solve_advanced(self, start_val: dict[str, float], is_fade_out: bool=False) -> dict[tuple[str, str], float]:
        values: dict[tuple[str, str], float] = dict()
        op: float = 1.0
        if is_fade_out:
            op = -1.0
        for id, param in self.params.items():
            value: float = start_val.get(id, 0) + (op * param.solve())
            values[('Parameter', id)] = value
        return values

    # Read from file and return instantiated expression object
    @staticmethod
    def load(file_path: Path) -> Expression:
        with open(file_path, 'r') as file:
            data = json.load(file, parse_int=float)
            params = Param.load(data['Parameters'])
            expression = Expression(file_path.name.split('.')[0], params)
        return expression

# Class for managing exclusive motions of a model
class Exclusive:
    def __init__(self, model: Model) -> None:
        self.model: Model = model
        self.st: float = 0.0
        self.items: Queue[QueuedMotion] = Queue()
        self.buffer: QueuedMotion | None
        self.start: float = 0.0
        self.end: float = 0.0
        return
    
    # Decentralised animation solver, calculates frame data
    def tick(self, st: float) -> dict[tuple[str, str], float]:
        self.st = st
        # If last motion has ended
        if self.end < self.st:
            # If queue has items, pop from queue and play motion
            if not self.is_empty():
                self.skip()
            # If queue is empty and last motion was looping, requeue from buffer
            elif (self.buffer is not None) and (self.buffer.loop == True):
                temp = self.skip()
                assert(temp is not None)
                self.items.put(temp)
            # Otherwise player is idle
        # If motion is currently playing
        elif (self.buffer is not None) and (self.start <= self.st):
            relative_st: float = self.st - self.start + self.buffer.crop
            return self.buffer.motion.solve(relative_st)
        # Otherwise player is idle
        return dict()
    
    # Creates a placeholder transition to a target motion and returns them in a list of QueuedMotions
    # If you don't know which function to use for transitions (this or the one right below), use this and feed the output to the push_many function
    def make_transition(self, target: str | Motion, duration: float=default_transition_time, segment_type: int=1) -> list[QueuedMotion]:
        motion: Motion
        # Parse motion
        if type(target) is str:
            motion = self.model.motions[target]
            if motion is None:
                return False
        else:
            assert type(target) is Motion
            motion = target
        # Return a placeholder and the target in a list
        queue1: QueuedMotion = QueuedMotion('transition_placeholder', motion, wait=duration, crop=segment_type)
        queue2: QueuedMotion = QueuedMotion(motion.name, motion, crop=duration)
        return [queue1, queue2]

    # Generates a transition to the target motion using the model's current pose
    def gen_transition(self, target: str | Motion, duration: float=default_transition_time, segment_type: int=1) -> QueuedMotion:
        motion: Motion
        # Parse motion
        if type(target) is str:
            motion = self.model.motions[target]
            if motion is None:
                return False
        else:
            assert type(target) is Motion
            motion = target
        # Find out which parameters needs to transition
        start_val: dict[tuple[str, str], float] = dict()
        keys: list[tuple[str, str]] = motion.param_ids()
        for key in keys:
            if key in self.model.persistent:
                start_val[key] = self.model.persistent[key]
            else:
                start_val[key] = 0.0
        new_motion = motion.new_transition(start_val, duration, segment_type)
        queue: QueuedMotion = QueuedMotion(new_motion.name, new_motion)
        return queue
    
    # Enqueue an exclusive motion
    def push(self, motion: str | Motion, wait_seconds: float=0.0, crop_seconds: float=0.0, loop: bool=False) -> bool:
        temp: Motion
        # Parse motion
        if type(motion) is str:
            temp = self.model.motions[motion]
            if temp is None:
                return False
        else:
            assert type(motion) is Motion
            temp = motion
        entry = QueuedMotion(temp.name, temp, wait=wait_seconds, crop=crop_seconds, loop=loop)
        return self.push_raw(entry)

    # Enqueue an exclusive motion as a QueuedMotion
    def push_raw(self, entry: QueuedMotion) -> bool:
        try:
            self.items.put(entry)
        except:
            return False
        return True

    # Enqueue many QueuedMotions
    def push_many(self, entries: list[QueuedMotion]) -> list[bool]:
        lst: list[bool] = list()
        for entry in entries:
            lst.append(self.push_raw(entry))
        return lst

    # Dequeue an exclusive motion
    def pop(self) -> QueuedMotion | None:
        if self.is_empty():
            return None
        return self.items.get()

    # Cancel the current motion and start playing the next motion in queue
    def skip(self) -> QueuedMotion | None:
        loop_copy: QueuedMotion | None = None
        # If currently playing something, make a copy for returning later
        if self.buffer is not None:
            loop_copy = copy.deepcopy(self.buffer)
        # If queue is empty, clear buffer
        if self.is_empty():
            self.buffer = None
            self.start = 0.0
            self.end = 0.0
        # Else queue is not empty, pop from queue into buffer
        else:
            self.buffer = self.pop()
            # Condition already checked above, use assert to satisfy Pylance
            assert(self.buffer is not None)
            # Check for transition placeholder
            if (self.buffer.name == 'transition_placeholder'):
                # Dynamically generate a transition
                trans: QueuedMotion = self.gen_transition(self.buffer.motion, duration=self.buffer.wait, segment_type=int(self.buffer.crop))
                self.buffer = trans
            # Figure out start and end ticks
            if self.buffer.crop > self.buffer.motion.duration:
                self.buffer.crop = self.buffer.motion.duration
            self.start = self.st + self.buffer.wait
            self.end = self.start + self.buffer.motion.duration - self.buffer.crop
        return loop_copy
    
    # Skips all enqueued motions
    def clear(self) -> bool:
        self.items = Queue()
        self.buffer = None
        self.start = 0.0
        self.end = 0.0
        return True

    # Returns true if there are no currently enqueued exclusive motions
    def is_empty(self) -> bool:
        return (self.items.qsize() < 1)

    # Returns number of currently enqueued motions plus currently playing motions
    def length(self) -> float:
        n: int = 0
        if self.buffer is not None:
            n += 1
        n += self.items.qsize()
        return n

    # Returns currently enqueued motions plus currently playing motions
    def members(self) -> list[QueuedMotion]:
        lst: list[QueuedMotion] = list()
        if self.buffer is not None:
            lst.append(self.buffer)
        if not self.is_empty():
            lst.extend(list(self.items.queue))
        return copy.deepcopy(lst)
    
    # Import an exclusive as a dict
    @staticmethod
    def deserialise(serial: dict, model: Model) -> Exclusive:
        items: list = serial.get('items', list())
        for item in items:
            model.exclusive.push(item['motion'], item['wait'], item['crop'], item['loop'])
        return model.exclusive

    # Export an exclusive to a dict
    @staticmethod
    def serialise(exclusive: Exclusive) -> dict:
        queued_motions = exclusive.members()
        motion_names: list[dict[str, Any]] = list()
        for queued_motion in queued_motions:
            # Parse motions into string, use default if motion is a transition
            if queued_motion.motion.name.endswith('_transition'):
                motion_names.append({'motion': queued_motion.motion.name[:-11], 'wait': queued_motion.wait, 'crop': queued_motion.crop, 'loop': queued_motion.loop})
            else:
                motion_names.append({'motion': queued_motion.motion.name, 'wait': queued_motion.wait, 'crop': queued_motion.crop, 'loop': queued_motion.loop})
        serial: dict = dict()
        serial['items'] = motion_names
        return serial

# Class for managing inclusive motions of a model
class Inclusive:
    def __init__(self, model: Model) -> None:
        self.model: Model = model
        self.st: float = 0.0
        self.items: dict[Motion, tuple[float, float, float, float]] = dict()
        return
    
    # Decentralised animation solver, calculates frame data
    def tick(self, st: float) -> dict[tuple[str, str], float]:
        self.st = st
        framedata: dict[tuple[str, str], float] = dict()
        # Check each inclusive motion
        for motion, (min_wait, max_wait, start, end) in self.items.items():
            # If current loop has ended
            if end < self.st:
                self.generate_loop(motion)
            # If motion is currently playing
            elif start <= self.st:
                relative_st: float = self.st - start
                framedata.update(motion.solve(relative_st))
        return framedata
    
    # Add an inclusive motion
    def add(self, motion: str | Motion, min_wait: float, max_wait: float) -> bool:
        entry: tuple[float, float, float, float] = (min_wait, max_wait, 0.0, 0.0)
        temp: Motion
        # Parse motion
        if type(motion) is str:
            temp = self.model.motions[motion]
            if temp is None:
                return False
        else:
            assert type(motion) is Motion
            temp = motion
        return self.add_raw(temp, entry)

    def add_raw(self, motion: Motion, entry: tuple[float, float, float, float]) -> bool:
        try:
            self.items[motion] = entry
        except:
            return False
        return True

    def add_many(self, entries: dict[Motion, tuple[float, float, float, float]]) -> bool:
        try:
            self.items.update(entries)
        except:
            return False
        return True
    
    # Remove an inclusive motion
    def remove(self, motion: str | Motion) -> bool:
        temp: Motion
        if self.is_empty():
            return False
        # Parse motion
        elif type(motion) is str:
            temp = self.model.motions[motion]
            if temp is None:
                return False
        else:
            assert type(motion) is Motion
            temp = motion
        try:
            self.items.pop(temp)
        except:
            return False
        return True

    def remove_many(self, motions: list[str | Motion]) -> list[bool]:
        lst: list[bool] = list()
        for motion in motions:
            lst.append(self.remove(motion))
        return lst

    # Randomise a new cycle of animation to be played
    def generate_loop(self, motion: Motion) -> None:
        duration: float = motion.duration
        (min_wait, max_wait, _, _) = self.items[motion]
        rand = min_wait + (max_wait - min_wait)*random.random()
        start = self.st + rand
        end = start + duration
        self.items[motion] = (min_wait, max_wait, start, end)

    def clear(self) -> bool:
        self.items = dict()
        return True

    # Returns currently active inclusive motions
    def members(self) -> list:
        lst = list(self.items.items())
        return lst

    # Returns number of currently active inclusive motions
    def length(self) -> float:
        return len(self.items)

    # Returns true if there are no currently active inclusive motions
    def is_empty(self) -> bool:
        return not self.items
    
    # Import an inclusive as a dict
    @staticmethod
    def deserialise(serial: dict, model: Model) -> Inclusive:
        items: list[tuple[str, float, float]] = serial.get('items', list())
        for (motion, min, max) in items:
            model.inclusive.add(motion, min, max)
        for motion, _ in model.inclusive.items.items():
            model.inclusive.generate_loop(motion)
        return model.inclusive

    # Export an inclusive to a dict
    @staticmethod
    def serialise(inclusive: Inclusive) -> dict:
        serial: dict = dict()
        serial['items'] = [(motion.name, min, max) for motion, (min, max, _, _) in inclusive.items.items()]
        return serial

class ActiveExpr:
    def __init__(self, model: Model) -> None:
        self.model: Model = model
        self.st: float = 0.0
        self.items: set[Expression] = set()
        self.fading: dict[Motion, tuple[float, float, bool]] = dict()
        return
    
    def tick(self, st: float) -> dict[tuple[str, str], float]:
        self.st = st
        framedata: dict[tuple[str, str], float] = dict()
        temp: list[Motion] = list()
        # Setup any active expressions first
        for expr in self.items:
            start_val: dict[str, float]
            if self.model.renpy_model is not None:
                start_val = {k:framedata.get(('Parameter', k), float(self.model.renpy_model.common.model.parameters[k].default)) for k in expr.param_ids()}
            else:
                start_val = {k:framedata.get(('Parameter', k), 0) for k in expr.param_ids()}
            framedata.update(expr.solve_advanced(start_val))
        # Animate fades second
        for motion, (start, end, is_fade_out) in self.fading.items():
            # If fade is over, add it as an active expression and remove it from the dict
            if end < self.st:
                temp.append(motion)
                expr: Expression = self.model.expressions[motion.name.removesuffix("_fade")]
                if is_fade_out:
                    self.items.remove(expr)
                    start_val: dict[str, float]
                    if self.model.renpy_model is not None:
                        start_val = {k:framedata.get(('Parameter', k), float(self.model.renpy_model.common.model.parameters[k].default)) for k in expr.param_ids()}
                    else:
                        start_val = {k:framedata.get(('Parameter', k), 0) for k in expr.param_ids()}
                    framedata.update(expr.solve_advanced(start_val, is_fade_out=True))
                else:
                    self.items.add(expr)
            # If fade is currently in effect
            elif start <= self.st:
                relative_st: float = self.st - start
                framedata.update(motion.solve(relative_st))
        for motion in temp:
            self.fading.pop(motion)
        return framedata
    
    def add_remove(self, expr: str | Expression, fade_duration: float=default_fade_time, is_fade_out: bool=False) -> bool:
        temp: Expression
        # Parse expression
        if type(expr) is str:
            temp = self.model.expressions[expr]
            if temp is None:
                return False
        else:
            assert type(expr) is Expression
            temp = expr
        # Check if expression is already active
        is_fading: bool = temp.name in [motion.name for motion in self.fading.keys()]
        if not is_fade_out and (is_fading or self.items.issuperset({temp})):
            return False
        elif is_fade_out and not (is_fading or self.items.issuperset({temp})):
            return False
        # Skip animations if fade duration is zero
        if fade_duration <= 0:
            if is_fade_out:
                self.items.remove(temp)
                # Do this stupid calc for all expressions to find out what the end value is
                # Like why are expressions calculated as addition instead of overwrite which mf made this
                framedata: dict[tuple[str, str], float] = dict()
                for expr in self.items:
                    start_val: dict[str, float]
                    if self.model.renpy_model is not None:
                        start_val = {k:framedata.get(('Parameter', k), float(self.model.renpy_model.common.model.parameters[k].default)) for k in expr.param_ids()}
                    else:
                        start_val = {k:framedata.get(('Parameter', k), 0) for k in expr.param_ids()}
                    framedata.update(expr.solve_advanced(start_val))
                start_val: dict[str, float]
                if self.model.renpy_model is not None:
                    start_val = {k:framedata.get(('Parameter', k), float(self.model.renpy_model.common.model.parameters[k].default)) for k in temp.param_ids()}
                else:
                    start_val = {k:framedata.get(('Parameter', k), 0) for k in temp.param_ids()}
                self.model.persistent.update(temp.solve_advanced(start_val, is_fade_out=True))
            else:
                self.items.add(temp)
            return True
        # Otherwise create an animation and use it
        else:
            start_val: dict[str, float] = dict()
            for id in temp.param_ids():
                # If parameter not in persistent, add it from base model data
                if ('Parameter', id) not in self.model.persistent:
                    if self.model.renpy_model is None:
                        return False
                    self.model.persistent[('Parameter', id)] = self.model.renpy_model.common.model.parameters[id].default
                start_val[id] = self.model.persistent.get(('Parameter', id), 0)
            new_motion = temp.to_motion(start_val, fade_duration, is_fade_out)
            self.fading[new_motion] = (self.st, self.st + fade_duration, is_fade_out)
        return True
    
    def add(self, expr: str | Expression, fade_duration: float=default_fade_time) -> bool:
        return self.add_remove(expr, fade_duration, False)
    
    def remove(self, expr: str | Expression, fade_duration: float=default_fade_time) -> bool:
        return self.add_remove(expr, fade_duration, True)
    
    # Removes all active expressions
    def clear(self) -> bool:
        self.items = set()
        self.fading = dict()
        return True
    
    # Returns currently active expressions
    def members(self) -> list:
        lst = list(self.items)
        return lst

    # Returns number of currently active expressions
    def length(self) -> float:
        return len(self.items)

    # Returns true if there are no currently active expressions
    def is_empty(self) -> bool:
        return not self.items
    
    # Import an active expression as a dict
    @staticmethod
    def deserialise(serial: dict, model: Model) -> ActiveExpr:
        items: list[str] = serial.get('items', list())
        for item in items:
            model.activeExpr.add(item, 0.0)
        return model.activeExpr

    # Export an active expression to a dict
    @staticmethod
    def serialise(expr: ActiveExpr) -> dict:
        serial: dict = dict()
        serial['items'] = [x.name for x in expr.items]
        return serial
    
# Class for model
class Model:
    def __init__(self, name: str):
        self.name: str = name
        self.renpy_model = None
        self.motions: dict[str, Motion] = dict()
        self.expressions: dict[str, Expression] = dict()
        self.persistent: dict[tuple[str, str], float] = dict()
        self.exclusive: Exclusive = Exclusive(self)
        self.inclusive: Inclusive = Inclusive(self)
        self.activeExpr: ActiveExpr = ActiveExpr(self)
        return
    
    # Decentralised animation solver, mostly delegated to helper classes
    def tick(self, renpy_model, st: float) -> float:
        global FPS
        if self.renpy_model is None:
            self.renpy_model = renpy_model
        self.persistent.update(self.activeExpr.tick(st))
        self.persistent.update(self.inclusive.tick(st))
        self.persistent.update(self.exclusive.tick(st))
        for (target, id), value in self.persistent.items():
            if target == 'Model' and id == 'Opacity':
                # I have no clue how to make model transparent without making joints look weird
                pass
            # Part parameter value
            elif target == 'Parameter':
                renpy_model.blend_parameter(id, "Overwrite", value)
            # Part opacity
            elif target == 'PartOpacity':
                renpy_model.blend_opacity(id, "Overwrite", value)
        return 1.0/FPS
    
    def reset(self) -> bool:
        self.activeExpr.clear()
        self.inclusive.clear()
        self.exclusive.clear()
        self.persistent = dict()
        return True
    
    def __str__(self) -> str:
        output: str = f'Model name: {self.name}'
        for motion in self.motions.values():
            output += motion.__str__()
        for expression in self.expressions.values():
            output += expression.__str__()
        return output
    
    # Read from folder and return instantiated model object
    @staticmethod
    def load(game_dir: str, file_name: str) -> Model:
        live2d_path = Path(game_dir) / 'live2d' / file_name
        # Check if directory is a Live2D model folder
        if (not live2d_path.is_dir()) or (not (live2d_path / (file_name + '.model3.json')).is_file()):
            raise OSError(f'{live2d_path} is not a valid path')
        # Create an empty model
        model = Model(file_name)
        motions_dir = live2d_path / 'Motions'
        expressions_dir = live2d_path / 'Expressions'
        # Read each motion and populate the model
        for motion_entry in motions_dir.iterdir():
            motion_path = motions_dir / motion_entry
            if motion_path.is_file():
                motion = Motion.load(motion_path)
                model.motions[motion.name.split('.')[0]] = motion
        # Read each expression and populate the model
        for expression_entry in expressions_dir.iterdir():
            expression_path = expressions_dir / expression_entry
            if expression_path.is_file():
                expression = Expression.load(expression_path)
                model.expressions[expression.name.split('.')[0]] = expression
        return model
    
    # Import a model as a dict
    @staticmethod
    def deserialise(serial: dict, model: Model) -> Model:
        name: str = serial.get('name', str())
        # motions: dict[str, Motion] = {n:Motion.deserialise(m) for n, m in serial.get('motions', dict()).items()}
        # expressions: dict[str, Expression] = {n:Expression.deserialise(m) for n, m in serial.get('expressions', dict()).items()}
        model.persistent = serial.get('persistent', dict())
        Exclusive.deserialise(serial.get('exclusive', dict()), model)
        Inclusive.deserialise(serial.get('inclusive', dict()), model)
        ActiveExpr.deserialise(serial.get('activeExpr', dict()), model)
        # model.motions = motions
        # model.expressions = expressions
        # model.exclusive = exclusive
        # model.inclusive = inclusive
        # model.activeExpr = activeExpr
        return model
    
    # Export a model to a dict
    @staticmethod
    def serialise(model: Model) -> dict:
        serial: dict = dict()
        serial['name'] = model.name
        # serial['motions'] = {n:Motion.serialise(m) for n, m in model.motions.items()}
        # serial['expressions'] = {n:Expression.serialise(e) for n, e in model.expressions.items()}
        serial['persistent'] = model.persistent
        serial['exclusive'] = Exclusive.serialise(model.exclusive)
        serial['inclusive'] = Inclusive.serialise(model.inclusive)
        serial['activeExpr'] = ActiveExpr.serialise(model.activeExpr)
        return serial

# Set the default fade duration
@staticmethod
def set_default_fade_time(duration: float) -> None:
    global default_fade_time
    if not (isinstance(duration, float) or isinstance(duration, int)):
        raise TypeError('Duration must be a float')
    default_fade_time = float(duration)
    return

# Set the default transition duration
@staticmethod
def set_default_transition_time(duration: float) -> None:
    global default_transition_time
    if not (isinstance(duration, float) or isinstance(duration, int)):
        raise TypeError('Duration must be a float')
    default_transition_time = float(duration)
    return
