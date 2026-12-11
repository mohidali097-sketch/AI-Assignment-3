# University Timetable Scheduling --- Genetic Algorithm

A Python-based university timetable scheduling system developed for the
**Artificial Intelligence BSCS 5 Complex Computing Problem (CCP)**
assignment.

The system uses a **Genetic Algorithm (GA)** to generate university
timetables while handling hard constraints, soft preferences, room
requirements, teacher availability, course credit hours, and timetable
disruptions.


## Features

-   Genetic Algorithm based timetable generation
-   Automatically generated realistic university data
-   Editable:
    -   Sections
    -   Teachers
    -   Courses
    -   Rooms
    -   Time slots
    -   Friday prayer break
-   Teacher availability and preferences
-   Part-time teacher availability
-   Lecture/lab room compatibility
-   Room capacity checking
-   Section, teacher, and room clash prevention
-   Course credit-hour scheduling
-   Soft-constraint optimization
-   Repair operator for conflicting timetable events
-   Course block movement to reduce fragmentation
-   Minimal-change rescheduling after:
    -   Teacher unavailability
    -   Room closure
-   Web-based GUI using Python's built-in HTTP server
-   CSV timetable export
-   Experimental evaluation over multiple random seeds
-   Scalability testing
-   Mutation/population/repair ablation experiments
-   Optional convergence plot using Matplotlib

## Requirements

### Python

Python 3.8+ is recommended.

The main application uses Python's standard library, including:

-   `random`
-   `json`
-   `sys`
-   `time`
-   `copy`
-   `csv`
-   `statistics`
-   `http.server`

No external package is required to run the timetable GUI.

### Optional: Matplotlib

Matplotlib is only required when running the experiments if you want the
convergence graph.

Install it with:

``` bash
pip install matplotlib
```

If Matplotlib is not installed, the experiments still run, but
`convergence.png` will not be generated.

## Project Structure

The project can be kept as a single Python file:

``` text
project/
│
├── timetable_ga.py
├── README.md
└── convergence.png       # generated after experiments, if Matplotlib is installed
```

## How the System Works

The program represents every scheduled session as a chromosome gene:

``` text
(start_slot, room)
```

The teacher and section are fixed by the course data.

For example:

``` text
(8, 3)
```

means that the session starts at slot `8` and is assigned to room index
`3`.

The Genetic Algorithm then searches for a timetable with low constraint
violations and low soft-constraint cost.

### Genetic Algorithm Pipeline

``` text
Input Data
    ↓
Data Validation & Domain Construction
    ↓
Greedy Initial Population
    ↓
Repair Conflicts
    ↓
Fitness Evaluation
    ↓
Tournament Selection
    ↓
Course-Level Uniform Crossover
    ↓
Mutation
    ↓
Repair / Block Movement
    ↓
New Generation
    ↓
Best Timetable
```

## Data Model

The program generates four main types of entities.

### Sections

The default dataset contains approximately 16 sections.

Each section has:

``` text
id
name
size
```

Section sizes are randomly selected as either 25 or 50 students.

### Teachers

The default dataset contains approximately 35 teachers.

Each teacher has:

``` text
id
name
part
pref
unavail
```

Teacher preferences can include:

-   `noearly` --- avoid the first slot
-   `nolate` --- avoid the final slots

Teachers may also be part-time and unavailable on particular days or
periods.

### Rooms

The default dataset contains:

-   8 lecture rooms
-   5 laboratories

Rooms contain:

``` text
id
name
cap
lab
open
```

A laboratory course can only be assigned to a laboratory room, while a
lecture course cannot use a laboratory.

### Courses

The default dataset contains approximately 101 courses.

Each course contains:

``` text
id
name
lab
ch
sec
teacher
```

Where:

-   `lab` indicates whether it is a laboratory course
-   `ch` is the number of credit hours
-   `sec` is the assigned section
-   `teacher` is the assigned teacher

## Time Slots

By default, the system creates:

-   Monday--Friday
-   7 one-hour periods per day
-   Starting at 08:30
-   Friday break starting at 13:30

The GUI allows these settings to be changed.

The time-slot system also supports variable slot lengths. A session
automatically occupies enough consecutive slots to reach its required
duration.

## Constraints

### Hard Constraints

Hard constraints are given a very large penalty (`1000`) for every
violation.

The system checks:

1.  A teacher cannot teach two classes simultaneously.
2.  A room cannot host two classes simultaneously.
3.  A section cannot attend two classes simultaneously.
4.  Room capacity must accommodate the section.
5.  Lab courses must use lab rooms.
6.  Lecture courses cannot use lab rooms.
7.  Teachers can only be scheduled during available periods.
8.  Every course receives its required credit-hour sessions.
9.  Sessions must fit within valid consecutive time slots.
10. Friday break slots cannot be used.

The repair mechanism attempts to eliminate timetable clashes by moving
conflicting events to valid available slots and rooms.

### Soft Constraints

The fitness function also considers:

-   Student timetable gaps
-   More than three consecutive classes
-   Teacher time preferences
-   Course fragmentation
-   Use of multiple rooms
-   Teacher workload balance
-   Theory classes in the last period
-   Timetable movement cost during rescheduling

The weights are defined in the code:

``` python
W = dict(
    gap=3,
    run=4,
    pref=2,
    bal=1,
    frag=30,
    room=1,
    last=1,
    move=6
)
```

The high fragmentation weight encourages sessions belonging to the same
course to remain together where possible.

## Fitness Function

The main fitness value is:

``` text
Fitness = HARD × Hard Violations + Weighted Soft Penalty
```

where:

``` text
HARD = 1000
```

A lower fitness value is better.

Therefore, eliminating a hard constraint violation is much more
important than making a small improvement to a soft preference.

The system also reports the individual soft-constraint components so
that the results can be analyzed.

## Genetic Algorithm

The GA uses the following components.

### Population

A population of candidate timetables is maintained.

Default GUI settings:

``` text
Population = 30
Generations = 100
```

The experiment configuration uses different defaults depending on the
experiment.

### Initialization

The initial population is created using a randomized greedy
construction.

The algorithm first attempts to place all sessions of a course into a
clash-free consecutive block.

If that is not possible, sessions are placed individually and then
repaired.

### Selection

Tournament selection is used.

Three candidate solutions are randomly sampled, and the one with the
lowest fitness is selected.

### Crossover

The implementation uses **course-level uniform crossover**.

Instead of randomly mixing individual sessions, the sessions belonging
to an entire course are selected from one parent or the other.

This helps keep related course sessions together.

### Mutation

Several mutation behaviors are available:

1.  Relocate a session.
2.  Change its room.
3.  Move a session next to a sibling session of the same course.
4.  Move a session to the same period on another day.

The mutation probability is controlled by `pm`.

Default:

``` text
pm = 0.02
```

### Repair

The repair operator detects clashes and attempts to move conflicting
sessions to random valid slot-room combinations.

The repair operation only uses values inside the precomputed feasible
domains.

### Block Movement

A special block-movement operator attempts to move all sessions of a
multi-session course into a consecutive block.

This reduces the fragmentation soft penalty.

### Elitism

The best solutions from the previous generation are retained.

Default:

``` text
elite = 2
```

## Running the GUI

Save the Python file as:

``` text
timetable_ga.py
```

Then run:

``` bash
python timetable_ga.py
```

The terminal will display:

``` text
http://localhost:8000
```

Open the address in a browser:

``` text
http://localhost:8000
```

The interface allows you to:

1.  Edit timetable data.
2.  Change time-slot settings.
3.  Generate random data.
4.  Run the Genetic Algorithm.
5.  View the timetable.
6.  Switch between Section, Teacher, and Room views.
7.  Export the timetable as CSV.
8.  Reschedule after a teacher absence or room closure.

## Using the Web Interface

### 1. Data and Time Slots

The first section allows editing of:

-   Sections
-   Teachers
-   Courses
-   Rooms

You can also modify:

-   First slot start time
-   Friday break
-   Number of slots per day
-   Dataset scale

Click:

``` text
Apply changes
```

after editing the data.

### 2. Run the GA

Set:

``` text
Population
Generations
```

and click:

``` text
Run GA
```

The resulting timetable and evaluation summary are displayed in the
page.

### 3. View the Timetable

The timetable can be viewed by:

-   Section
-   Teacher
-   Room

This makes it easier to inspect student schedules, teacher schedules,
and room utilization.

### 4. Export CSV

Click:

``` text
Export CSV
```

to download the generated timetable in CSV format.

The exported data includes:

``` text
section
course
teacher
room
day
start_period
duration_slots
time
```

## Rescheduling

The program includes a rescheduling feature designed for real-world
timetable disruptions.

Two disruption types are supported:

### Teacher Unavailable

Select:

``` text
Disruption → teacher
```

Then select the teacher and affected day.

The system:

1.  Marks the teacher unavailable.
2.  Rebuilds the affected scheduling domains.
3.  Keeps the existing timetable as the starting point.
4.  Repairs invalid sessions.
5.  Runs a smaller GA.
6.  Penalizes unnecessary changes.

### Room Closed

Select:

``` text
Disruption → room
```

Then select the room.

The room is closed and the existing timetable is repaired.

### Minimal-Change Objective

During rescheduling, the system compares the new timetable with the
original timetable.

The `move` soft penalty increases when sessions change:

``` python
move = sum(a != b for a, b in zip(ch, ref))
```

This encourages the algorithm to make the smallest practical number of
changes.

## Experiments

The program has a built-in experiment mode.

Run:

``` bash
python timetable_ga.py exp
```

You can also specify the number of generations:

``` bash
python timetable_ga.py exp 200
```

The experiments include:

### Multiple Random Seeds

The default experiment performs 10 runs using different random seeds and
reports:

-   Hard violations
-   Soft penalty
-   Runtime

Mean and population standard deviation are reported.

### Error Analysis

The program calculates the average weighted contribution of each
soft-constraint category.

This helps identify which factors contribute most to the final timetable
cost.

### Scalability

The program evaluates:

``` text
50%
100%
150%
```

of the base dataset.

It reports:

-   Number of events
-   Hard violations
-   Soft penalty
-   Runtime

### Parameter Study / Ablation

The program tests several configurations:

``` text
pm=0.005
pm=0.02
pm=0.06
no repair
pop=15
pop=80
```

This provides evidence about the effect of mutation rate, repair, and
population size.

### Convergence Plot

If Matplotlib is installed, the program creates:

``` text
convergence.png
```

The graph shows the best fitness value across generations for the 10
random seeds.

## Important Implementation Details

### Domain Construction

For each course session, the program precomputes:

-   Valid time slots
-   Valid rooms

A room is valid only when:

``` text
room is open
AND room type matches course type
AND room capacity >= section size
```

A time slot is valid only when the teacher is available and the required
session duration fits.

### Variable-Length Time Slots

The `span()` function determines how many consecutive slots are required
for a session.

This allows the program to handle slots that are not necessarily exactly
one hour long.

For example, a 60-minute session can occupy two consecutive 30-minute
slots.

### Friday Break

The Friday break is represented as blocked slots.

If the requested Friday break time does not match an actual slot start
time, the program generates a warning.

## Command Reference

### Start Web Application

``` bash
python timetable_ga.py
```

### Run Experiments

``` bash
python timetable_ga.py exp
```

### Run Experiments for a Specific Number of Generations

``` bash
python timetable_ga.py exp 200
```

## Example Workflow

``` text
1. Start the program
       ↓
2. Open http://localhost:8000
       ↓
3. Review/edit sections, teachers, rooms and courses
       ↓
4. Configure time slots
       ↓
5. Click Apply Changes
       ↓
6. Set population and generations
       ↓
7. Click Run GA
       ↓
8. Inspect the timetable
       ↓
9. Export CSV
       ↓
10. Simulate a teacher absence or room closure
       ↓
11. Run Repair Timetable
       ↓
12. Compare the number of changed sessions
```

## Evaluation Metrics

The system reports the following metrics:

  Metric                  Description
  ----------------------- ------------------------------------------------
  Hard violations         Number of violated hard constraints
  Soft penalty            Weighted cost of soft constraints
  Runtime                 Time required to generate the timetable
  Convergence             Fitness improvement across generations
  Scalability             Performance as dataset size increases
  Parameter sensitivity   Effect of GA parameters
  Robustness              Variation across multiple random seeds
  Movement count          Number of sessions changed during rescheduling

A good timetable should have:

``` text
Hard violations → 0
Soft penalty → Low
Runtime → Low
Movement count → Low during rescheduling
```

## Limitations

The current implementation has several limitations:

1.  It implements a Genetic Algorithm only; Simulated Annealing is not
    included.
2.  The default dataset is synthetically generated rather than collected
    from the university.
3.  Student elective enrollment/clash data is not explicitly modeled.
4.  The teacher preference model currently uses only simple `noearly`
    and `nolate` preferences.
5.  The system does not include a database for persistent data storage.
6.  The web interface is implemented using Python's built-in HTTP server
    rather than a full web framework.
7.  The optimization is heuristic, so it does not guarantee a globally
    optimal timetable.
8.  The default experiments use relatively small numbers of runs for
    scalability and ablation testing.
9.  There is no authentication or multi-user support.
10. Manual timetable editing with live constraint highlighting is not
    implemented.

## Academic Integrity / Project Context

This implementation is intended for the university CCP project and
follows the assignment requirement that the core search logic be
implemented by the students rather than relying on a single
off-the-shelf optimization solver.

The assignment specifically requires the project to investigate at least
two distinct AI approaches and compare them using evidence. The current
code provides the GA implementation and its experimental framework; a
separate Simulated Annealing implementation would be required to fully
satisfy that comparison requirement.

## Suggested Future Improvements

Possible extensions include:

-   Implement Simulated Annealing.
-   Compare GA and SA using the same dataset and evaluation metrics.
-   Add student elective conflict data.
-   Add Pareto/multi-objective optimization.
-   Add live constraint-violation highlighting.
-   Add database persistence.
-   Add authentication for department users.
-   Add downloadable PDF timetable reports.
-   Add richer teacher preference rules.
-   Add building/location constraints.
-   Add a manual timetable editing mode.
-   Add an explanation feature showing why a slot could not be assigned.
-   Benchmark against a standard timetable solver.

## Troubleshooting

### Port 8000 is already in use

The application uses:

``` text
localhost:8000
```

If another process is using the port, stop that process or change the
`HTTPServer` port in the Python file.

### Matplotlib is missing

You may see:

``` text
matplotlib missing: pip install matplotlib for plots
```

Install it with:

``` bash
pip install matplotlib
```

The main GUI does not require Matplotlib.

### Invalid or infeasible data

The data builder validates references and generates warnings when:

-   A course references an unknown section.
-   A course references an unknown teacher.
-   No compatible room exists.
-   No feasible slot exists.
-   The Friday break does not match a slot.

Check the warning message shown by the interface before running the GA.

## Authors

**Course:** Artificial Intelligence --- BSCS 5\
**Assignment:** Complex Computing Problem (CCP)\
**Project:** Intelligent University Timetable Scheduling

Add your group information here:

``` text
Group Number:
Member 1:
Member 2:
Member 3:
Member 4:
```

## License

This project was developed as an academic university assignment. Use and
modification should follow the requirements of the course and
university.
