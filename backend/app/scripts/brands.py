"""Popular brands among USDA's ~2M branded rows: these get embeddings for search by meaning.

Every other brand is kept too, but found by its words only. Matched against the normalised
`brand_name`, falling back to `brand_owner`.
"""

MAX_PER_BRAND = 250
# Other brands: how many times one product name is kept. Store-brand copies repeat each other.
MAX_PER_NAME = 3

_BRANDS = """
365 everyday value|365 whole foods market|amy's|annie's|applegate|arnold|aunt jemima|babybel|
banquet|banza|barebells|barilla|ben and jerry's|ben's original|bertolli|betty crocker|
beyond meat|birch benders|birds eye|blue diamond|blue diamond almonds|bob's red mill|boar's head|
body fortress|bolthouse farms|breyers|brownberry|built bar|built|bumble bee|bush's best|butterball|
cabot|califia farms|campbell's|cascadian farm|celsius|cheerios|cheetos|cheez-it|chef boyardee|
chex mix|chicken of the sea|chobani|clif|clif bar|coca-cola|colavita|core power|cracker barrel|
crystal farms|daisy|dannon|dave's killer bread|de cecco|del monte|digiorno|dole|doritos|dunkin'|
dymatize|earthbound farm|eggland's best|eggo|eggo waffles|egglife|eden foods|entenmann's|evol|
fage|fairlife|fiber one|fig newtons|foster farms|franz|french's|frito-lay|fritos|frosted flakes|
g hughes|gatorade|gardein|ghost|good culture|good and gather|good foods|goya|grape-nuts|great value|
green giant|grenade|haagen-dazs|halo top|healthy choice|heinz|hellmann's|hershey's|hidden valley|
hillshire farm|honest tea|honeycrisp|hormel|hot pockets|hu|hunt's|idahoan|impossible|jello|
jennie-o|jif|jimmy dean|johnsonville|just bare|justin's|kashi|kellogg's|kerrygold|kettle brand|
kevin's natural foods|kind|king arthur flour|kings hawaiian|king's hawaiian|kirkland signature|
kite hill|kodiak|kodiak cakes|kraft|lactaid|lakanto|land o lakes|land o'lakes|larabar|lay's|
lean cuisine|legendary foods|lenny and larry's|lightlife|lindt|lucky charms|m and m's|
magic spoon|mahatma|marie callender's|maruchan|mccormick|met-rx|minute|minute maid|minute rice|
mission|monster energy|morningstar farms|muscle milk|muscletech|nabisco|naked juice|nasoya|
nature valley|nature's own|nature's path|near east|nissin|no cow|nutella|nutrabolt|oatly|
ocean spray|ocean's halo|old el paso|old trapper|oikos|one|optimum nutrition|ore-ida|oreo|orgain|oroweat|
oscar mayer|ortega|outer aisle|p3|pacific foods|pam|panera bread|pepperidge farm|pepsi|perdue|
perfect bar|philadelphia|pillsbury|planters|pop-tarts|popchips|premier protein|prego|pringles|
progresso|propel|protein one|pure protein|quaker|quest|quest nutrition|rao's homemade|rao's|
red baron|red bull|reese's|rice-a-roni|ritz|rold gold|ronzoni|royo|rxbar|ryse|sabra|san pellegrino|
sara lee|sargento|silk|simple mills|simply orange|siggi's|skinnypop|skinny pop|skippy|smart balance|
smartfood|smucker's|snickers|so delicious|special k|sprite|stacy's|starbucks|starkist|stonyfield|
stouffer's|success|sun-maid|sunbutter|sweet baby ray's|swanson|taco bell|talenti|the laughing cow|
think|thinkthin|thomas|thomas'|tillamook|tofurky|tostitos|total 0%|triscuit|tropicana|trader joe's|
two good|tyson|uncle ben's|utz|v8|van's|vital farms|vital proteins|vitacoco|wasa|welch's|
wheat thins|wheaties|wholly guacamole|wild planet|wonder|yasso|yoplait|zevia|zone perfect
"""

BRANDS: frozenset[str] = frozenset(
    b.strip() for b in _BRANDS.replace("\n", "").split("|") if b.strip()
)
