class DriverSetting:
    def __init__(self, id, displayNameWithAccelerator, availableInSettingsRing=False, displayName=None, defaultVal=None, useConfig=True):
        self.id = id; self.defaultVal = defaultVal; self.useConfig = useConfig
class BooleanDriverSetting(DriverSetting): pass
class NumericDriverSetting(DriverSetting): pass
